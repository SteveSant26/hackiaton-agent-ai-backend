import sys
import os
import json

# Ensure backend is importable when run from workspace root
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from application.services.risk_scoring_service import RiskScoringService

svc = RiskScoringService()

p1 = {"company": {"tax_id": "1790012345001"}}
p2 = {"company": {"tax_id": "1790012345002"}}

print("Running RiskScoringService.compute for two tax_ids with empty payloads (missing inputs)...\n")

r1 = svc.compute(p1)
print("TAX_ID:", p1["company"]["tax_id"]) 
print("final_score:", r1.get("final_score"))
print("imputation:", r1.get("imputation"))
print("details top 3:", [d["variable"] for d in r1.get("details", [])[:3]])
print(json.dumps(r1, ensure_ascii=False, indent=2)[:1200])
print("\n---\n")

r2 = svc.compute(p2)
print("TAX_ID:", p2["company"]["tax_id"]) 
print("final_score:", r2.get("final_score"))
print("imputation:", r2.get("imputation"))
print("details top 3:", [d["variable"] for d in r2.get("details", [])[:3]])
print(json.dumps(r2, ensure_ascii=False, indent=2)[:1200])
