"""Transparent weighted ranking of quotes with verified user-entered criteria."""
from decimal import Decimal, InvalidOperation

CRITERIA={"price":False,"quality":True,"warranty":True,"delivery":False}

def rank_offers(rows,weights):
    if len(rows)<2: raise ValueError("Compare at least two offers.")
    if set(weights)!=set(CRITERIA): raise ValueError("Invalid criteria.")
    if len({r["currency"] for r in rows})!=1 or len({r["product"] for r in rows})!=1:
        raise ValueError("Choose one product and currency.")
    def number(value):
        try: v=Decimal(str(value))
        except (InvalidOperation,TypeError): raise ValueError("Enter all enabled criteria for every offer.")
        if not v.is_finite(): raise ValueError("Enter all enabled criteria for every offer.")
        return v
    w={k:number(v) for k,v in weights.items()}
    if any(v<0 for v in w.values()) or sum(w.values())<=0: raise ValueError("Set positive weights.")
    data = {}
    for k,weight in w.items():
        if weight==0: continue
        vals=[number(r[k]) for r in rows]
        if any(v<0 for v in vals): raise ValueError("Criteria cannot be negative.")
        if k=="quality" and any(not 1<=v<=5 for v in vals): raise ValueError("Quality must be 1–5.")
        if k=="price" and any(v<=0 for v in vals): raise ValueError("Prices must be positive.")
        data[k]=vals
    scores=[]
    for i,r in enumerate(rows):
        score=Decimal(0)
        for k,vals in data.items():
            low,high=min(vals),max(vals)
            normalized=Decimal(1) if low==high else ((vals[i]-low) if CRITERIA[k] else (high-vals[i]))/(high-low)
            score+=w[k]*normalized
        scores.append({**r,"score":float(score*100/sum(w.values()))})
    return sorted(scores,key=lambda r:(-r["score"],r["offer_id"]))
