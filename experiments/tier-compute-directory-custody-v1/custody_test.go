package custody

import (
 "crypto/sha256"
 "encoding/hex"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "strings"
 "syscall"
 "testing"
)

func digest(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }

// read-only Linux fixture; caller must independently authenticate the root and
// serialize any future mutations. Rechecks reduce, not eliminate, TOCTOU.
func scan(root string, maxEntries int, maxBytes int64, hook func()) (int, error) {
 if maxEntries < 1 || maxEntries > 1024 || maxBytes < 1 || maxBytes > 1048576 { return 0, fmt.Errorf("invalid budget") }
 fd, err := syscall.Open(root, syscall.O_RDONLY|syscall.O_DIRECTORY|syscall.O_NOFOLLOW|syscall.O_CLOEXEC, 0)
 if err != nil { return 0, err }
 d := os.NewFile(uintptr(fd), root)
 defer d.Close()
 before, err := d.Stat()
 if err != nil { return 0, err }
 names, err := d.Readdirnames(maxEntries+1)
 if err != nil && err != io.EOF { return 0, err }
 if len(names) > maxEntries { return 0, fmt.Errorf("entry budget") }
 var total int64
 for _, name := range names {
  raw, e := hex.DecodeString(name)
  if e != nil || len(raw)!=32 || strings.ToLower(name)!=name { return 0, fmt.Errorf("invalid object name") }
  nfd, e := syscall.Openat(fd,name,syscall.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK|syscall.O_CLOEXEC,0)
  if e != nil { return 0,e }
  f := os.NewFile(uintptr(nfd),name)
  st,e := f.Stat()
  if e != nil || !st.Mode().IsRegular() || st.Size()>maxBytes-total { f.Close(); return 0,fmt.Errorf("nonregular or byte budget") }
  bytes,e := io.ReadAll(io.LimitReader(f,maxBytes-total+1))
  after, se := f.Stat()
  f.Close()
  if e!=nil || se!=nil || int64(len(bytes))>maxBytes-total || !os.SameFile(st,after) || st.Size()!=after.Size() || !st.ModTime().Equal(after.ModTime()) || digest(bytes)!=name { return 0,fmt.Errorf("content identity or budget") }
  if hook!=nil { hook(); hook=nil }
  nfd,e=syscall.Openat(fd,name,syscall.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK|syscall.O_CLOEXEC,0)
  if e!=nil { return 0,e }
  check:=os.NewFile(uintptr(nfd),name)
  again,e:=check.Stat()
  check.Close()
  if e!=nil || !os.SameFile(st,again) || st.Size()!=again.Size() || !st.ModTime().Equal(again.ModTime()) { return 0,fmt.Errorf("entry changed") }
  total+=int64(len(bytes))
 }
 pathNow,e:=os.Lstat(root)
 dirNow,de:=d.Stat()
 if e!=nil || de!=nil || !os.SameFile(before,pathNow) || !before.ModTime().Equal(dirNow.ModTime()) { return 0,fmt.Errorf("directory changed") }
 return len(names),nil
}
func put(t *testing.T,root,content string) string { t.Helper(); p:=filepath.Join(root,digest([]byte(content))); if e:=os.WriteFile(p,[]byte(content),0600);e!=nil{t.Fatal(e)};return p }
func TestDirectoryCustody(t *testing.T) {
 cases:=[]struct{name string; setup func(*testing.T,string) func(); entries int; bytes int64; want int; pass bool}{
 {"empty",func(t *testing.T,r string)func(){return nil},2,20,0,true},
 {"exact-budgets",func(t *testing.T,r string)func(){put(t,r,"ab");put(t,r,"cd");return nil},2,4,2,true},
 {"entry-overflow",func(t *testing.T,r string)func(){put(t,r,"a");put(t,r,"b");put(t,r,"c");return nil},2,20,0,false},
 {"byte-overflow",func(t *testing.T,r string)func(){put(t,r,"ab");put(t,r,"cd");return nil},2,3,0,false},
 {"bad-name",func(t *testing.T,r string)func(){if e:=os.WriteFile(filepath.Join(r,"bad"),[]byte("x"),0600);e!=nil{t.Fatal(e)};return nil},2,20,0,false},
 {"bad-digest",func(t *testing.T,r string)func(){p:=put(t,r,"a");if e:=os.WriteFile(p,[]byte("b"),0600);e!=nil{t.Fatal(e)};return nil},2,20,0,false},
 {"symlink",func(t *testing.T,r string)func(){other:=put(t,t.TempDir(),"x");if e:=os.Symlink(other,filepath.Join(r,filepath.Base(other)));e!=nil{t.Fatal(e)};return nil},2,20,0,false},
 {"fifo",func(t *testing.T,r string)func(){if e:=syscall.Mkfifo(filepath.Join(r,digest([]byte("x"))),0600);e!=nil{t.Fatal(e)};return nil},2,20,0,false},
 {"directory",func(t *testing.T,r string)func(){if e:=os.Mkdir(filepath.Join(r,digest([]byte("x"))),0700);e!=nil{t.Fatal(e)};return nil},2,20,0,false},
 {"same-content-replacement",func(t *testing.T,r string)func(){p:=put(t,r,"x");return func(){if e:=os.Rename(p,p+".old");e!=nil{t.Fatal(e)};put(t,r,"x")}},2,20,0,false},
 {"symlink-replacement",func(t *testing.T,r string)func(){p:=put(t,r,"x");other:=put(t,t.TempDir(),"x");return func(){if e:=os.Remove(p);e!=nil{t.Fatal(e)};if e:=os.Symlink(other,p);e!=nil{t.Fatal(e)}}},2,20,0,false},
 {"root-replacement",func(t *testing.T,r string)func(){put(t,r,"x");return func(){if e:=os.Rename(r,r+".old");e!=nil{t.Fatal(e)};if e:=os.Mkdir(r,0700);e!=nil{t.Fatal(e)};put(t,r,"x");t.Cleanup(func(){os.RemoveAll(r+".old")})}},2,20,0,false},
 {"in-place-change",func(t *testing.T,r string)func(){p:=put(t,r,"x");return func(){if e:=os.WriteFile(p,[]byte("longer"),0600);e!=nil{t.Fatal(e)}}},2,20,0,false},
 }
 for _,c:=range cases {t.Run(c.name,func(t *testing.T){r:=t.TempDir();hook:=c.setup(t,r);n,e:=scan(r,c.entries,c.bytes,hook);if (e==nil)!=c.pass || n!=c.want {t.Fatalf("got %d %v want %d pass %v",n,e,c.want,c.pass)};t.Logf("count=%d error=%v",n,e)})}
 t.Run("root-symlink",func(t *testing.T){r:=t.TempDir();link:=filepath.Join(t.TempDir(),"link");if e:=os.Symlink(r,link);e!=nil{t.Fatal(e)};if _,e:=scan(link,2,20,nil);e==nil{t.Fatal("symlink accepted")}})
 t.Run("invalid-budget",func(t *testing.T){if _,e:=scan(t.TempDir(),1025,20,nil);e==nil{t.Fatal("unbounded entries accepted")}})
}
