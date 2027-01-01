"""Fixed-lexicon phoneme budget matching sherpa 2.0.4's Kokoro lexicon path.
Only for the pinned no-rule_fst lexicon frontend; rejects OOV/unknown phones.
Production must compare these counts with the actual fixed frontend debug trace.
"""
from __future__ import annotations
import re,unicodedata
from pathlib import Path

def cjk(c):
 n=ord(c);return 0x3400<=n<=0x9fff or 0xf900<=n<=0xfaff or 0x20000<=n<=0x2fa1f or 0x3000<=n<=0x303f
PUNCT=str.maketrans({'，':',','、':',','；':';','：':',',':':',','。':'.','？':'?','！':'!','…':'...'})
def words(text):
 out=[];buf=''
 for c in unicodedata.normalize('NFC',text.translate(PUNCT)):
  if c.isspace() or c in ',.;:!?' or cjk(c):
   if buf:out.append(buf);buf=''
   out.append(' ' if c.isspace() else c)
  else:buf+=c
 if buf:out.append(buf)
 return out
class PinnedLexiconBudget:
 def __init__(self,model,zh_path,en_path):
  p=Path(model);self.phones={line.rsplit(' ',1)[0] for line in (p/'tokens.txt').read_text().splitlines() if line.strip()};self.lex={}
  for f in [en_path,zh_path]:
   for line in Path(f).read_text().splitlines():
    if not line.strip():continue
    w,*ph=line.split();self.lex[w.lower()]=ph
  self.max_try=max(len(w) for w in self.lex)
 def trace(self,text):
  ww=words(text);i=0;tokens=[];matches=[]
  while i<len(ww):
   if ww[i]==' ' or ww[i] in ',.;:!?':
    if ww[i] not in self.phones:raise ValueError('missing punctuation/space phone')
    tokens.append(ww[i]);i+=1;continue
   found=False
   for n in range(min(self.max_try,len(ww)-i),0,-1):
    key=''
    for j in range(i,i+n):
     if j>i and not(key and cjk(key[-1]) and cjk(ww[j][0])):key+=' '
     key+=ww[j].lower()
    if key in self.lex:
     pp=self.lex[key];missing=set(pp)-self.phones
     if missing:raise ValueError('lexicon uses unknown actual phone '+repr(missing))
     tokens+=pp;matches.append((key,pp));i+=n;found=True;break
   if not found:raise ValueError('unmatched source word (do not permit silent skip): '+ww[i])
  return {'inner_phone_tokens':len(tokens),'wrapped_phone_tokens':len(tokens)+2,'tokens':tokens,'lexicon_matches':matches}
 def count(self,text):return self.trace(text)['wrapped_phone_tokens']
 def group_cues(self,cues,cap=480,target=None):
  # Never cut phonemes or omit a caption. Split only at existing full-cue boundaries.
  # Every resulting source paragraph is measured; max 510 model tokens is not a character cap.
  groups=[];cur=[]
  for cue in cues:
   q=cur+[cue];text=''.join(c['speech'] for c in q);n=self.count(text)
   if n>cap:
    if not cur:raise ValueError('one source cue exceeds real token budget; edit its semantic clauses explicitly')
    groups.append(cur);cur=[cue]
    if self.count(cue['speech'])>cap:raise ValueError('single cue exceeds actual model budget')
   else:cur=q
  if cur:groups.append(cur)
  return groups
