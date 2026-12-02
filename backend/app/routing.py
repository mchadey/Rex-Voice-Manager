"""Resolve only recognized native routes against tenant-local inventory."""
import re

def resolve(action, data, domain, nodes):
    action=(action or "").strip().lower()
    data=(data or "").strip()
    def result(kind,label,target=None):
        return {"kind":kind,"label":label,"target":target}
    if action=="menu-top":
        return result("repeat","Repeat this menu")
    if action in ("menu-exit","hangup") or (action=="menu-exec-app" and data=="hangup"):
        return result("exit","Exit menu" if action=="menu-exit" else "End call")
    if action=="menu-exec-app" and data.startswith("transfer "):
        action,data="transfer",data[9:].strip()
    if action=="menu-sub":
        matches=[n for n in nodes if n["kind"]=="ivr" and data in (n["id"],n["name"])]
    elif action=="transfer":
        m=re.fullmatch(r"(\*99\d+|\d+) XML ([^\s]+)",data)
        if not m:
            return result("unresolved","Unresolved technical route")
        number,context=m.groups()
        if context!=domain:
            return result("cross-domain","Non-local context")
        vm=number.startswith("*99")
        matches=[n for n in nodes if n["number"]==(number[3:] if vm else number) and (n["kind"]=="voicemail" if vm else n["kind"]!="voicemail")]
    else:
        return result("unresolved","Unresolved technical route")
    if len(matches)!=1:
        return result("ambiguous" if matches else "unresolved","Ambiguous destination" if matches else "Unresolved destination")
    n=matches[0]
    return result(n["kind"],f'{n["name"] or n["number"]} ({n["number"]})'+(" [disabled]" if n.get("enabled") is False else ""),n["id"])
