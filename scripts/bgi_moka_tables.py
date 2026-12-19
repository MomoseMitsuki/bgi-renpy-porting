"""Read the Magical Charming contract tables as data. No imports from the port."""
from __future__ import annotations

import ast

from bgi_extract import require


class Tables:
    """Expand only the literal constructs used by the four registry files.

    Dict expansions retain per-key source lines. Unknown syntax is an error.
    In particular no Python code objects, module imports or user calls are run.
    """
    def __init__(self, index):
        self.index = index
        self.env = {}
        self.lines = {}
        self.base = index.game / "python-packages/moka_bgi"
        for module, last in (("framework_arrays","SORTS"), ("framework_work","WORK_ARITIES"),
                             ("card_decks","MARIE_DECK_COMMANDS"), ("core","RANGE_EXPRESSION_CONTRACTS")):
            self.path = self.base / (module+".py")
            self.tree = ast.parse(index.read(self.path), filename=str(self.path))
            for n in self.tree.body:
                if isinstance(n, (ast.Assign, ast.AugAssign, ast.For)):
                    self.statement(n, self.env)
                if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id == last:
                    break
            else:
                raise ValueError(f"缺表 {self.path} {last}")

    def bind(self, t, value, env, line):
        if isinstance(t, ast.Name):
            env[t.id] = value
        elif isinstance(t, ast.Tuple):
            require(len(t.elts)==len(value), t.lineno)
            for part, v in zip(t.elts,value):
                self.bind(part,v,env,line)
        elif isinstance(t,ast.Subscript):
            dest = self.value(t.value,env)
            key = self.value(t.slice,env)
            dest[key] = value
            self.lines[id(dest)][key] = line
        else:
            raise ValueError(ast.dump(t)[:100])

    def statement(self,n,env):
        if isinstance(n,ast.For) and not n.orelse:
            for val in self.value(n.iter,env):
                local = env.copy()
                self.bind(n.target,val,local,n.lineno)
                for child in n.body:
                    self.statement(child,local)
        elif isinstance(n,ast.Assign):
            v = self.value(n.value,env)
            for t in n.targets:
                self.bind(t,v,env,n.lineno)
        elif isinstance(n,ast.AugAssign) and isinstance(n.op,ast.Add):
            self.bind(n.target,self.value(n.target,env)+self.value(n.value,env),env,n.lineno)
        else:
            raise ValueError(f"{self.path}#{n.lineno} 不支持的表语句")

    def expand(self,n,env,depth=0):
        if depth==len(n.generators):
            yield self.value(n.key,env),self.value(n.value,env)
            return
        loop = n.generators[depth]
        require(not loop.is_async and not loop.ifs,n.lineno)
        for val in self.value(loop.iter,env):
            local = env.copy()
            self.bind(loop.target,val,local,n.lineno)
            yield from self.expand(n,local,depth+1)

    def value(self,n,env):
        def v(x):
            return self.value(x,env)
        if n is None:
            return None
        if isinstance(n,ast.Constant):
            return n.value
        if isinstance(n,ast.Name):
            require(n.id in env, f"{self.path}#{n.lineno} 未收录的表变量 {n.id}")
            return env[n.id]
        if isinstance(n,ast.Tuple):
            result = []
            for part in n.elts:
                if isinstance(part,ast.Starred):
                    result.extend(v(part.value))
                else:
                    result.append(v(part))
            return tuple(result)
        if isinstance(n,(ast.Dict,ast.DictComp)):
            d, loc = {}, {}
            self.lines[id(d)] = loc
            if isinstance(n,ast.Dict):
                for key,expr in zip(n.keys,n.values):
                    val = v(expr)
                    if key is None:
                        d.update(val)
                        loc.update(self.lines.get(id(val),dict.fromkeys(val,expr.lineno)))
                    else:
                        name = v(key)
                        d[name] = val
                        loc[name] = key.lineno
            else:
                for k,val in self.expand(n,env):
                    d[k] = val
                    loc[k] = n.key.lineno
            return d
        if isinstance(n,ast.Subscript):
            return v(n.value)[v(n.slice)]
        if isinstance(n,ast.Slice):
            return slice(v(n.lower),v(n.upper),v(n.step))
        if isinstance(n,ast.IfExp):
            return v(n.body if v(n.test) else n.orelse)
        if isinstance(n,ast.Compare) and len(n.ops)==1 and isinstance(n.ops[0],ast.Eq):
            return v(n.left)==v(n.comparators[0])
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):
            return -v(n.operand)
        if isinstance(n,ast.BinOp):
            if isinstance(n.op,ast.Add):
                return v(n.left)+v(n.right)
            if isinstance(n.op,ast.Sub):
                return v(n.left)-v(n.right)
            if isinstance(n.op,ast.Mult):
                left,right = v(n.left),v(n.right)
                require(isinstance(right,int) and 0<=right<=1024,n.lineno)
                return left*right
        if isinstance(n,ast.JoinedStr):
            return "".join(v(x) for x in n.values)
        if isinstance(n,ast.FormattedValue) and v(n.format_spec)=="02d":
            return f"{v(n.value):02d}"
        if isinstance(n,ast.Call) and not n.keywords:
            args = [v(x) for x in n.args]
            fn = ast.unparse(n.func)
            if fn=="range":
                values = range(*args)
                require(len(values)<=10000,n.lineno)
                return values
            if fn=="frozenset":
                return frozenset(*args)
            if fn=="dict.fromkeys":
                d = dict.fromkeys(*args)
                self.lines[id(d)] = dict.fromkeys(d,n.lineno)
                return d
            if isinstance(n.func,ast.Attribute):
                obj = v(n.func.value)
                if n.func.attr=="items" and isinstance(obj,dict):
                    return obj.items()
                if n.func.attr=="values" and isinstance(obj,dict):
                    return obj.values()
                if n.func.attr=="startswith" and isinstance(obj,str):
                    return obj.startswith(*args)
                if n.func.attr=="endswith" and isinstance(obj,str):
                    return obj.endswith(*args)
        raise ValueError(f"{self.path}#{n.lineno} 表含未知语法 {ast.dump(n)[:100]}")

    def ref(self,table,key):
        return self.index.ref(self.path,self.lines[id(self.env[table])][key])
