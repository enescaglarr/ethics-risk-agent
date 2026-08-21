"""Run the rule engine over the bootcamp dataset and report agreement.

The dataset is synthetic and label-noisy (see README), so disagreement is
expected; this script exists to quantify it and to surface engine gaps.
"""
import pandas as pd
from ethics_agent.engine import analyze

df = pd.read_excel("Ethical_Risk_Statements_v5.xlsx")
uniq = df.drop_duplicates("Statement_Text").copy()
res = uniq.Statement_Text.apply(analyze)
uniq["eng_category"] = res.apply(lambda a: a.category)
uniq["eng_risk"] = res.apply(lambda a: a.risk_level)

# dataset's 'Relationship' is a Conflict sub-type in the case spec
uniq["ds_category"] = uniq.Category.replace({"Relationship": "Conflict"})
eng_risk3 = uniq.eng_risk.replace({"Red Flag": "High", "Neutral": "Low"})

print(f"unique statements: {len(uniq)}")
print(f"category agreement: {(uniq.eng_category == uniq.ds_category).mean():.1%}")
print(f"risk agreement (3-level): {(eng_risk3 == uniq.Risk_Rate).mean():.1%}")
print("\nengine category vs dataset category\n", pd.crosstab(uniq.eng_category, uniq.ds_category))
print("\nengine risk vs dataset risk\n", pd.crosstab(uniq.eng_risk, uniq.Risk_Rate))
print("\ncategory disagreements (sample):")
print(uniq[uniq.eng_category != uniq.ds_category][["Statement_Text", "ds_category", "eng_category"]].head(15).to_string(index=False))
