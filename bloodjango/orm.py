"""Immutable filters, keyset pagination and exact grouped rollups over a read snapshot."""
from dataclasses import dataclass,replace
from .db import check,PG,plan

@dataclass(frozen=True)
class Query:
    read:object
    predicates:tuple=()
    ordering:tuple=("id",)
    projection:tuple=()
    links:tuple=()

    def field(self,name):
        check(isinstance(name,str) and name in ["id","revision",*(f["name"] for f in self.read.fields)],"unknown column")
        return name

    def filter(self,**kwargs):
        return replace(self,predicates=self.predicates+tuple(kwargs.items()))

    def values(self,*fields):
        return replace(self,projection=tuple(self.field(f) for f in fields))

    def order_by(self,*names):
        check(names and len(names)<=8)
        for n in names:self.field(n.removeprefix("-"))
        return replace(self,ordering=names)

    def select_related(self,*fields):
        for name in fields:self.read.parent(name)
        return replace(self,links=fields)

    def after(self,last_id):
        check(self.ordering==("id",) and type(last_id) is int and last_id>=0,"cursor needs ascending id")
        return self.filter(id__gt=last_id)

    def source(self):
        # Blood validates identifiers and supplies the projected base relation.
        sql=plan("relation",self.read.role,self.read.m)
        clauses=[]
        args=[]
        ops={"eq":"=","gt":">","gte":">=","lt":"<","lte":"<=","ne":"<>"}
        check(len(self.predicates)<=20)
        for key,value in self.predicates:
            name,_,op=key.partition("__")
            self.field(name)
            op=op or "eq"
            kind=next((f["kind"] for f in self.read.fields if f["name"]==name),"integer")
            values=value if op=="in" else [value]
            check(type(values) in (list,tuple) and len(values)<=100)
            for cell in values:
                check((kind=="text" and isinstance(cell,str) and len(cell)<=2048 and chr(0) not in cell) or
                      (kind!="text" and type(cell) is int and -(2**62)<=cell<2**62),"field type")
            if op=="in":
                clauses.append(name+" IN ("+",".join("?" for _ in values)+")" if values else "1=0")
            else:
                check(op in ops,"unknown lookup")
                clauses.append(name+ops[op]+"?")
            args.extend(values)
        check(len(args)<=900)
        return " FROM ("+sql+") AS bj_source"+(" WHERE "+" AND ".join(clauses) if clauses else ""),args

    def all(self,limit=100):
        check(type(limit) is int and 1<=limit<=500)
        source,args=self.source()
        order=[s.removeprefix("-")+(" DESC" if s.startswith("-") else " ASC") for s in self.ordering]
        if not any(s.removeprefix("-")=="id" for s in self.ordering): order.append("id ASC")
        check(not self.links or not self.projection or set(self.links)<=set(self.projection),"include relation ids")
        sql="SELECT "+(",".join(self.projection) or "*")+source+" ORDER BY "+",".join(order)+" LIMIT ?"
        rows=self.read.db.all(sql,[*args,limit])
        for link in self.links:
            related=self.read.related(link,rows)
            for row in rows:row.setdefault("_related",{})[link]=related.get(str(row[link]))
        return rows

    def aggregate(self,field,group=None):
        self.field(field)
        check(any(f["name"]==field and f["kind"] in ("stock","integer","money") for f in self.read.fields))
        source,args=self.source()
        rollup="SUM("+field+")" if PG else "bj_exact("+field+",1)"
        sql="SELECT "+(self.field(group)+" AS bucket," if group else "")+"COUNT(*) AS records,"+rollup+" AS total,MIN("+field+") AS minimum,MAX("+field+") AS maximum"+source
        if group:sql+=" GROUP BY "+group+" ORDER BY "+group+" LIMIT 501"
        rows=self.read.db.all(sql,args)
        check(len(rows)<=500,"narrow the grouping")
        for row in rows:row["total"]=str(row["total"] or 0)
        return rows
