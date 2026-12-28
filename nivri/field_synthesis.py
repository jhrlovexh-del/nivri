"""Search local edits without supplying any project-specific replacement text."""

import re

from . import workshop
from .store import require

SEARCH = r"""def solve(request):
    import ast, io, tokenize, warnings, re, string
    source=request["source"]
    def signature(text):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.dump(ast.parse(text))
    def issues(text):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            compile(text,"candidate.py","exec",dont_inherit=True)
            return [(w.lineno,w.category.__name__,str(w.message)) for w in caught]
    reference=signature(source)
    steps=[]
    count=0
    tips=request["order"]
    original=source
    for turn in range(24):
        problems=issues(source)
        if not problems:
            return dict(steps=steps,trials=count)
        line,kind,diagnostic=problems[0]
        lines=source.splitlines(keepends=True)
        offsets=[0]
        for text in lines: offsets.append(offsets[-1]+len(text))
        start=offsets[line-1]
        tokens=[t for t in tokenize.generate_tokens(io.StringIO(source).readline)
                if t.start[0]<=line<=t.end[0] and t.type in (tokenize.STRING,tokenize.NUMBER,tokenize.OP,tokenize.NAME)]
        def options(method):
            if method=='member' and not turn:
                for seat,answer in request['proposals']:
                    if not answer.strip() or '\n' in answer:continue
                    old=lines[line-1].rstrip('\r\n')
                    indent=old[:len(old)-len(old.lstrip())]
                    yield start,start+len(old),indent+answer.strip(),seat
            if method=='canonical':
                for token in tokens:
                    if token.type not in (tokenize.NUMBER,tokenize.STRING):continue
                    try:
                        with warnings.catch_warnings():
                            warnings.simplefilter('ignore')
                            value=ast.literal_eval(token.string)
                    except (SyntaxError,ValueError):continue
                    yield offsets[token.start[0]-1]+token.start[1], offsets[token.end[0]-1]+token.end[1],repr(value),None
            if method=='prefix':
                for token in tokens:
                    if token.type!=tokenize.STRING:continue
                    begin=offsets[token.start[0]-1]+token.start[1]
                    for symbol in sorted(set(string.ascii_lowercase)&set(source)):
                        yield begin,begin,symbol,None
            if method=='compose':
                for token in tokens:
                    if token.type!=tokenize.STRING or len(token.string)>5000:continue
                    begin=offsets[token.start[0]-1]+token.start[1]
                    value=token.string
                    for char in sorted(set(diagnostic)&set(string.punctuation)&set(value)):
                        positions=[j for j,c in enumerate(value) if c==char]
                        if not 2<=len(positions)<=24:continue
                        group=value
                        for j in reversed(positions):
                            candidate=group[:j]+char+group[j:]
                            try:
                                if signature(candidate)==signature(value):group=candidate
                            except (ValueError,SyntaxError):pass
                        if group!=value:yield begin,begin+len(value),group,None
            if method=='duplicate':
                for token in tokens:
                    begin=offsets[token.start[0]-1]+token.start[1]
                    for j,char in enumerate(token.string):
                        if char in string.punctuation and char in diagnostic:
                            yield begin+j,begin+j,char,None
        chosen=None
        for method in tips:
            for left,right,new,seat in options(method):
                if count>=request.get("limit",128): return dict(blocked="budget",trials=count)
                if source[left:right]==new or len(new)>(5100 if method=="compose" else 1600):continue
                count+=1
                candidate=source[:left]+new+source[right:]
                if candidate.count('\n')!=source.count('\n'):continue
                try:
                    if signature(candidate)!=reference:continue
                    if len(issues(candidate))>=len(problems):continue
                except (SyntaxError,ValueError,RecursionError):continue
                chosen=dict(left=left,right=right,new=new,method=method,seat=seat,line=line,kind=kind)
                source=candidate
                break
            if chosen:break
        if not chosen: return dict(blocked="no equivalent edit",trials=count)
        steps.append(chosen)
    return dict(blocked="edit limit",trials=count)
"""

METHODS = ("member", "duplicate", "prefix", "canonical", "compose")


def proposal_line(text):
    lines = text.strip().splitlines()
    if len(lines) == 3 and re.fullmatch(r"```(?:py|python)?", lines[0], re.I) and lines[2] == "```":
        return lines[1]
    return text


def synthesize(text, replies, learned, limit=128):
    proposed = [
        (r["seat"], proposal_line(r["reply"]["text"]))
        for r in replies
        if r["reply"].get("finish") == "stop"
    ]
    order = sorted(METHODS, key=lambda method: -learned.get(method, 0))
    result = workshop.execute(SEARCH, dict(source=text, proposals=proposed, order=order, limit=limit))
    require("actual" in result, "solver exceeded sandbox budget")
    plan = result["actual"]
    plan["order"] = order
    for step in plan.get("steps", []):
        text = text[: step["left"]] + step["new"] + text[step["right"] :]
    return text, plan
