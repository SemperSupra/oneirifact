package snapshot

import (
 "crypto/sha256"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "reflect"
 "sort"
 "syscall"
 "testing"
)

type stamp struct { Dev, Ino, Links uint64; Size int64; M, C syscall.Timespec }
func stat(f *os.File) (stamp,error) { var s syscall.Stat_t; e:=syscall.Fstat(int(f.Fd()),&s); return stamp{uint64(s.Dev),s.Ino,uint64(s.Nlink),s.Size,s.Mtim,s.Ctim},e }
func openat(fd int,name string, flags int)(*os.File,error){ n,e:=syscall.Openat(fd,name,flags|syscall.O_NOFOLLOW|syscall.O_CLOEXEC|syscall.O_NONBLOCK,0);if e!=nil{return nil,e};return os.NewFile(uintptr(n),name),nil }
func hash(b []byte)string{return fmt.Sprintf("%x",sha256.Sum256(b))}
func snap(root *os.File, limit int, capBytes int64)(map[string]stamp,error){
 d,e:=openat(int(root.Fd()),".",syscall.O_RDONLY|syscall.O_DIRECTORY);if e!=nil{return nil,e};defer d.Close()
 names,e:=d.Readdirnames(limit+1);if e!=nil&&e!=io.EOF{return nil,e};if len(names)>limit{return nil,fmt.Errorf("entry budget")};sort.Strings(names)
 result:=map[string]stamp{};var used int64
 for _,n:=range names{
  f,e:=openat(int(root.Fd()),n,syscall.O_RDONLY);if e!=nil{return nil,e}
  a,e:=stat(f);info,ie:=f.Stat();if e!=nil||ie!=nil||!info.Mode().IsRegular()||a.Links!=1||a.Size<0||a.Size>capBytes-used{f.Close();return nil,fmt.Errorf("object policy")}
  b,e:=io.ReadAll(io.LimitReader(f,capBytes-used+1));z,ze:=stat(f);f.Close();if e!=nil||ze!=nil||a!=z||int64(len(b))!=a.Size||hash(b)!=n{return nil,fmt.Errorf("content changed")};used+=int64(len(b));result[n]=a
 }
 return result,nil
}
// Caller supplies a trusted anchor path. Two snapshots detect bounded changes,
// not arbitrary races or a substitute for serialized mutation authority.
func verify(anchor string, hook func(), limit int, capBytes int64)error{
 if limit<1||limit>64||capBytes<1||capBytes>65536{return fmt.Errorf("budget policy")}
 a,e:=openat(-100,anchor,syscall.O_RDONLY|syscall.O_DIRECTORY);if e!=nil{return e};defer a.Close()
 root,e:=openat(int(a.Fd()),"objects",syscall.O_RDONLY|syscall.O_DIRECTORY);if e!=nil{return e};defer root.Close()
 before,e:=stat(root);if e!=nil{return e};one,e:=snap(root,limit,capBytes);if e!=nil{return e};if hook!=nil{hook()};two,e:=snap(root,limit,capBytes);if e!=nil{return e};if !reflect.DeepEqual(one,two){return fmt.Errorf("snapshot differs")}
 again,e:=openat(int(a.Fd()),"objects",syscall.O_RDONLY|syscall.O_DIRECTORY);if e!=nil{return e};defer again.Close();after,e:=stat(again);if e!=nil||before!=after{return fmt.Errorf("root changed")}
 check,e:=os.Lstat(anchor);if e!=nil{return e};ai,e:=a.Stat();if e!=nil||!os.SameFile(ai,check){return fmt.Errorf("anchor changed")};return nil
}
func must(t *testing.T,e error){t.Helper();if e!=nil{t.Fatal(e)}}
func put(t *testing.T,r,s string)string{t.Helper();p:=filepath.Join(r,hash([]byte(s)));must(t,os.WriteFile(p,[]byte(s),0600));return p}
func TestSnapshot(t *testing.T){
 for _,name:=range []string{"stable","empty","added","removed","replacement","same-size-restored-mtime","hardlink","root-replaced","anchor-replaced","symlink","byte-budget","entry-budget"}{t.Run(name,func(t *testing.T){
  parent:=t.TempDir();a:=filepath.Join(parent,"anchor");r:=filepath.Join(a,"objects");must(t,os.MkdirAll(r,0700));var p,q string;if name!="empty"{p=put(t,r,"aa");q=put(t,r,"bb")};lim:=2;var budget int64=4;pass:=name=="stable"||name=="empty";var hook func()
  switch name{
  case "added":lim=3;budget=6;hook=func(){put(t,r,"cc")}
  case "removed":hook=func(){must(t,os.Remove(q))}
  case "replacement":hook=func(){must(t,os.Rename(p,filepath.Join(parent,"old")));put(t,r,"aa")}
  case "same-size-restored-mtime":hook=func(){s,e:=os.Stat(p);must(t,e);must(t,os.WriteFile(p,[]byte("zz"),0600));must(t,os.Chtimes(p,s.ModTime(),s.ModTime()))}
  case "hardlink":hook=func(){must(t,os.Link(p,filepath.Join(parent,"alias")))}
  case "root-replaced":hook=func(){must(t,os.Rename(r,filepath.Join(a,"old")));must(t,os.Mkdir(r,0700));put(t,r,"aa");put(t,r,"bb")}
  case "anchor-replaced":hook=func(){must(t,os.Rename(a,filepath.Join(parent,"old")));must(t,os.MkdirAll(r,0700));put(t,r,"aa");put(t,r,"bb")}
  case "symlink":hook=func(){must(t,os.Remove(p));must(t,os.Symlink(q,p))}
  case "byte-budget":budget=3
  case "entry-budget":lim=1
  };e:=verify(a,hook,lim,budget);if (e==nil)!=pass{t.Fatalf("pass=%v error=%v",pass,e)};t.Logf("expected pass=%v error=%v",pass,e)
 })}
}
