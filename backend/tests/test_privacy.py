import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import numpy as np
from app.privacy.k_anonymity import anonymize
from app.privacy.differential_privacy import laplace_noise

def test_k_anonymity_suppresses_small_groups() -> None:
    """Check that direct identifiers are removed and remaining groups meet k."""
    df=pd.DataFrame([{"name":str(i),"age":20+i%2,"gender":"F","department":"MCA","semester":1,"pincode":"560001"} for i in range(12)])
    out,report=anonymize(df,4)
    assert "name" not in out.columns
    assert all(n>=4 for n in out.groupby(["age","gender","department","semester","pincode"],dropna=False).size())
    assert report["after_risk"]==0
def test_laplace_noise_and_scale() -> None:
    """Check the seeded Laplace result is noisy and less variable at higher epsilon."""
    a=laplace_noise(20,1,1,rng=np.random.default_rng(5)); b=laplace_noise(20,1,10,rng=np.random.default_rng(5))
    assert a!=20 and abs(b-20)<abs(a-20)
