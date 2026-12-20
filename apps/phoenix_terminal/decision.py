"""Experiment 218 revised routing. Classification never grants permission to execute a tool."""
import re
from dataclasses import dataclass
import subprocess
import math

@dataclass(frozen=True)
class Scope:
    routes:tuple
    publisher:bool=False

def scope(q):
    options=q['questions']['route']['criteria']
    return Scope(tuple(options),'publisher' in options.get('web','').lower())

short={'local':'Respond, explain, write, or code without looking anything up.',
       'web':'Search the internet for public facts or updates.',
       'page':'Read a specific page the user provided.',
       'documents':'Use a local or attached source.',
       'memory':'Recall what the user previously said about themselves.'}

def plan(text,s):
    t=' '.join(text.lower().replace('’',"'").split())
    def has(pattern):
        return re.search(r'\b(?:'+pattern+r')\b',t) is not None
    private=has(r"offline|private|confidential|stay local|without (?:using )?(?:the )?(?:web|internet|browsing|search)|(?:do not|don't|never|no) (?:use|search|browse|open|visit|fetch|look|check|web|internet|online|external)")
    doc=has(r'attach(?:ment|ments|ed)|upload(?:ed)?|screenshot|(?:the|my|our|this) (?:local )?(?:itinerary|handbook|pdf|log|notes|spreadsheet|contract|documents?|files?)|[\w-]+\.(?:pdf|docx?|xlsx?|md|txt)')
    recall=has(r"what (?:have |do |did )?(?:i|you) (?:say|tell|told|remember|prefer|mention|share)|what(?:'s| is| was| are) my (?:usual|preferred|favorite|favourite)|do you remember (?:what|my|where|when)|recall my")
    recall=recall or has(r"(?:did|have) i (?:say|tell|told|mention|share)|(?:i|we) (?:previously|earlier) (?:said|told|mentioned)")
    if doc or recall:
        return ('documents' if doc else 'memory') if ('documents' if doc else 'memory') in s.routes else 'local',None
    if private:return 'local',None
    build=has(r'(?:write|create|build|develop|implement|design|code|generate) (?:me )?(?:a |an |the )?(?:standalone |new |python |small |simple )?(?:mcp|program|script|function|app|code|tool|skill|extension|html|website|bot|plugin|web scraper)')
    capability=has(r'(?:do you have access|are you able|are you capable|what can you do|can you access)') and not has(r'and (?:tell|find|check|summarize|read|give|search)')
    if capability or build:return 'local',None
    explicit=has(r'search (?:for |on )?(?:the )?(?:web|internet|online|github|google)|(?:check|browse|look on|use) (?:the )?(?:web|internet|google)|(?:look|find|search) [^?.!]{0,40}(?:online|on github|on the web)|(?:public|independent|credible|external|online|official) sources|google (?:this|it|the)|web search')
    current=has(r'weather|forecast|breaking news|(?:latest|today.s|live|current|recent|up.to.date) (?:[\w/-]+ ){0,3}(?:news|rates?|stories|scores?|results|headlines|updates?|prices?|release|version|reports?)')
    page='page' in s.routes and has(r'read|open|visit|fetch|skim|check|summari[sz]e|review|access')
    quoted=has(r'rewrite|rephrase|translate|proofread|explain the phrase|draft (?:a |an )?(?:message|email)')
    if quoted:return 'local',None
    request=has(r"(?:^|please |(?:can|could|would|will) you (?:please )?)search for (?:me |us )?(?!my |our |the attached |the file |this file )")
    concept=has(r"explain (?:what|how|why)|(?:difference|differences|relationship) between|define|(?:what|how) (?:is|are|does|do) (?:a|an|the)")
    if concept and not current and not page and not request and not has(r"(?:please |you |^)(?:search|browse|look up|check|find|research)|with (?:sources|citations)"):
        return 'local',None
    explicit=explicit or request
    current=current or has(r"(?:who won|score of|result of|how did .{1,30} do) .{0,50}(?:today|last night|yesterday|this week|last week)")
    if explicit or (current and not page) or (page and s.publisher and has(r'news|stories|headlines|articles|reporting')):
        return ('web' if 'web' in s.routes else 'local'),None
    if page:return 'page',None
    # Only offer actions already available to the caller. Ambiguous public requests
    # still get D1, with a local default if confidence is insufficient.
    choices={x:short[x] for x in s.routes if x in short and x not in ('documents','memory')}
    if len(choices)<=1:return 'local',None
    return None,dict(state=text,questions=dict(route=dict(type='choice',
        instructions='Choose the necessary source. Prefer local for general knowledge and writing. Use web only when a lookup is requested or current data is necessary.',
        criteria=choices)))


def query(text, routes):
    """Build an advisory request. Only the caller knows which sources are available."""
    if not isinstance(text,str) or not text.strip() or len(text)>1500:
        raise ValueError('Expected a request of 1 to 1500 characters')
    if not isinstance(routes,list) or not 1<=len(routes)<=len(short) or any(
            not isinstance(r,str) or r not in short for r in routes) or 'local' not in routes:
        raise ValueError('Expected available sources including local')
    return dict(state=text,questions=dict(route=dict(type='choice',criteria={k:short[k] for k in routes})))

def decide(request,predict):
    """Keep staffing and skill choices separate. Rules have no synthetic confidence."""
    questions=request.get('questions')
    text=request.get('state')
    if not isinstance(questions,dict) or list(questions)!=['route'] or not isinstance(text,str):
        return predict(request)
    options=questions['route']['criteria']
    if 'local' not in options or set(options)-short.keys() or text.lstrip().startswith('{'):
        return predict(request)
    fixed,payload=plan(text,scope(request))
    if fixed:
        return dict(answers=dict(route=dict(choice=fixed)),source='rule',device='CPU')
    reply=predict(payload)
    answer=reply['answers']['route']
    choice,score=answer['choice'],answer['confidence']
    if (choice not in payload['questions']['route']['criteria'] or
            type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=1):
        raise ValueError('Invalid D1 response')
    if score<{'local':.75,'web':.70,'page':.75}[choice]:
        return dict(answers=dict(route=dict(choice='local')),source='deferred-local',device=reply['device'])
    reply['source']='d1'
    return reply

def vulkan_rtx(exe):
    result=subprocess.run([exe,'--list-devices'],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,timeout=10,check=True,
        encoding='utf8',errors='replace')
    matches=re.findall(r'(?im)^\s*(Vulkan\d+):\s*(NVIDIA [^\r\n(]*\bRTX\b[^\r\n(]*)',result.stdout)
    if not matches:
        raise RuntimeError('D1 requires NVIDIA RTX Vulkan. Keeping local routing.')
    return next((pair for pair in matches if '4050' in pair[1]),matches[0])
