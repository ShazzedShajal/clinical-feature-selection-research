"""Parser tests on small HAND-WRITTEN fixtures that mimic the official file formats
(values are invented; these are not research data)."""
import numpy as np, pytest
from src.data.registry import load, parse_arff

ARFF = """@relation 'Chronic_Kidney_Disease'
@attribute 'age' numeric
@attribute 'bp' numeric
@attribute 'sg' {1.005,1.010,1.015,1.020,1.025}
@attribute 'al' {0,1,2,3,4,5}
@attribute 'su' {0,1,2,3,4,5}
@attribute 'rbc' {normal,abnormal}
@attribute 'pc' {normal,abnormal}
@attribute 'pcc' {present,notpresent}
@attribute 'ba' {present,notpresent}
@attribute 'bgr' numeric
@attribute 'bu' numeric
@attribute 'sc' numeric
@attribute 'sod' numeric
@attribute 'pot' numeric
@attribute 'hemo' numeric
@attribute 'pcv' numeric
@attribute 'wbcc' numeric
@attribute 'rbcc' numeric
@attribute 'htn' {yes,no}
@attribute 'dm' {yes,no}
@attribute 'cad' {yes,no}
@attribute 'appet' {good,poor}
@attribute 'pe' {yes,no}
@attribute 'ane' {yes,no}
@attribute 'class' {ckd,notckd}
@data
48,80,1.020,1,0,?,normal,notpresent,notpresent,121,36,1.2,?,?,15.4,44,7800,5.2,yes,yes,no,good,no,no,ckd
7,50,1.020,4,0,?,normal,notpresent,notpresent,?,18,0.8,?,?,11.3,38,6000,?,no,\tno,no,good,no,no,ckd\t
40,80,1.025,0,0,normal,normal,notpresent,notpresent,140,10,1.2,135,5,15,48,10400,4.5,no,no,no,good,no,no,notckd,
"""

def test_arff_rules(tmp_path):
    df, names, log = parse_arff(ARFF)
    assert len(df) == 3 and len(names) == 25
    assert df.loc[1, "dm"] == "no" and df.loc[1, "class"] == "ckd"         # R1 tab strip
    assert log and log[0]["rule"] == "R3"                                     # trailing comma row
    assert np.isnan(df.loc[0, "rbc"]) if isinstance(df.loc[0, "rbc"], float) else False

def test_arff_malformed_fails():
    bad = ARFF.replace("40,80,1.025", "40,80,1.025,EXTRA")
    with pytest.raises(ValueError):
        parse_arff(bad)

def test_ckd_loader_alias_and_target(tmp_path):
    f = tmp_path / "chronic_kidney_disease_full.arff"; f.write_text(ARFF)
    X, y, ft, log = load("ckd_uci_336", f)
    assert "wc" in X.columns and "rc" in X.columns and y.tolist() == [1, 1, 0]
    assert any(r.get("rule") == "column alias (documented)" for r in log["rules_applied"])
    assert X["dm"].tolist() == ["yes", "no", "no"]

def test_ckd_unknown_column_fails(tmp_path):
    f = tmp_path / "x.arff"; f.write_text(ARFF.replace("'ane'", "'anemia_x'"))
    with pytest.raises(ValueError):
        load("ckd_uci_336", f)

def test_cleveland_and_diabetes(tmp_path):
    c = tmp_path / "processed.cleveland.data"
    c.write_text("63.0,1.0,1.0,145.0,233.0,1.0,2.0,150.0,0.0,2.3,3.0,0.0,6.0,0\n"
                 "67.0,1.0,4.0,160.0,286.0,0.0,2.0,108.0,1.0,1.5,2.0,3.0,?,2\n")
    X, y, ft, log = load("cleveland_uci_45", c)
    assert y.tolist() == [0, 1] and X["thal"].isna().tolist() == [False, True]
    assert X["ca"].dtype.kind == "f" and log["target_raw_counts"] == {0: 1, 2: 1}
    d = tmp_path / "diabetes_data_upload.csv"
    d.write_text("Age,Gender,Polyuria,class\n40,Male,No,Positive\n58,Female,Yes,Negative\n")
    X, y, ft, _ = load("early_diabetes_uci_529", d)
    assert ft == {"Age": "numeric", "Gender": "categorical", "Polyuria": "categorical"} and y.tolist() == [1, 0]
