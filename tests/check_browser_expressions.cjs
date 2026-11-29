// Local syntax audit uses the Acorn parser already bundled with this Node build.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const parserModule={exports:{}};
vm.runInNewContext(process.binding('natives')['internal/deps/acorn/acorn/dist/acorn'],{exports:parserModule.exports,module:parserModule});
const source=fs.readFileSync(process.argv[2],'utf8'),ast=parserModule.exports.parse(source,{ecmaVersion:'latest',sourceType:'module',locations:true});
function visit(node,fn){if(!node||typeof node!=='object')return;fn(node);for(const [key,value]of Object.entries(node))if(key!=='loc'&&value&&typeof value==='object')if(Array.isArray(value))value.forEach(x=>visit(x,fn));else visit(value,fn);}
const context={JSON,id:'example-study',clip:'walking',time:.31,route:'motion',style:'activity',child:{schema:'oneirifact.shared-human-design/v2'},c:{id:'example-study',configurations:['male','female']},expectedCensus:{male:{parts:[],systems:[]},female:{parts:[],systems:[]}},phase:.137,sex:'male',layer:'male-endocrine',oracleName:'fixture',width:390,height:844};
visit(ast,node=>{if(node.type==='FunctionDeclaration')context[node.id.name]={toString:()=>source.slice(node.start,node.end)};});
const result=[];let relay=0;
function compile(node){
 if(node.type==='Identifier'&&node.name==='expression'){relay++;return;}
 if(node.type==='ConditionalExpression'){compile(node.consequent);compile(node.alternate);return;}
 assert(['Literal','TemplateLiteral'].includes(node.type),'Unreviewed dynamic eval argument '+node.type+' at '+node.loc.start.line);
 const expression=node.type==='Literal'?node.value:vm.runInNewContext(source.slice(node.start,node.end),context);
 assert.equal(typeof expression,'string');new vm.Script(expression,{filename:process.argv[2]+':eval-line-'+node.loc.start.line});result.push({line:node.loc.start.line,kind:node.type,bytes:expression.length});
}
visit(ast,node=>{if(node.type==='CallExpression'&&node.callee.type==='Identifier'&&['value','until'].includes(node.callee.name))compile(node.arguments[0]);});
console.log(JSON.stringify({status:'PASS_COMPILED_ALL_BROWSER_EXPRESSIONS',expressions:result.length,forwarding_relays:relay,rows:result},null,2));
