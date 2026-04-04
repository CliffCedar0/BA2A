#!/usr/bin/env python
"""Full timed benchmark: Source + Cross-Dataset, all models including XGBoost.
Records train / predict / LLM audit times per model.
Framework name: SABER (Standardised Auditable Battery Evaluation and Reporting)
"""
from __future__ import annotations
import json, os, sys, time, random, pickle, warnings
from pathlib import Path
import numpy as np
import pandas as pd
warnings.filterwarnings("ignore")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
os.environ.setdefault("BATTERYCLAW_LLM_BACKEND", "openai")
os.environ.setdefault("BATTERYCLAW_LLM_MODEL", "qwen2.5:7b")
os.environ.setdefault("OPENAI_API_KEY", "ollama")
os.environ.setdefault("OPENAI_BASE_URL", "http://localhost:11434/v1")

from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, ConstantKernel, WhiteKernel
from sklearn.linear_model import Ridge
from xgboost import XGBRegressor
import torch, torch.nn as nn

# ── Data paths ──
DEFAULT_DATA_ROOT = Path(__file__).resolve().parent.parent / "data" / "battery_dataset1.tar" / "battery_dataset1"
DATA_DIR = Path(
    os.environ.get(
        "BATTERYCLAW_LU_DATA_DIR",
        str(DEFAULT_DATA_ROOT / "data"),
    )
).resolve()
LABEL_CSV = Path(
    os.environ.get(
        "BATTERYCLAW_LU_LABEL_CSV",
        str(DEFAULT_DATA_ROOT / "label" / "label.csv"),
    )
).resolve()
LIU_CSV = Path(
    os.environ.get(
        "BATTERYCLAW_LIU_CSV",
        str(Path(__file__).resolve().parent.parent / "data" / "vin93.csv"),
    )
).resolve()

# ── Data loading ──
def load_pkl(fp):
    with open(fp, "rb") as f:
        objs = []
        try:
            while True: objs.append(pickle.load(f))
        except EOFError: pass
    return objs[3][0], dict(objs[3][1])

def extract_features(arr, meta, max_mileage):
    soc=arr[:,2]; vp=arr[:,0]; vx=arr[:,3]; vn=arr[:,4]; ic=np.abs(arr[:,1]); tx=arr[:,5]; tn=arr[:,6]; rt=arr[:,7]
    mil=float(meta.get("mileage",0)); dt=np.diff(rt); cah=float(ic[:-1].dot(dt)/3600) if len(dt)>0 else 0
    raw=np.array([float(rt[-1]-rt[0]),float(soc[0]),float(soc[-1]),float(soc[-1]-soc[0]),mil,
        float(ic.mean()),float(ic.max()),float(vp.mean()*22),float(vp.max()*22),float(vp.mean()),
        float(vx.max()-vn.min()),float((tx+tn).mean()/2),float(tx.max()-tn.min()),float((vx-vn).max()),cah])
    imb=float((vx-vn).max()); lab=int(meta.get("label",0))
    try: slope=float(np.polyfit(soc[soc>0][:10],vp[soc>0][:10],1)[0]) if (soc>0).sum()>=10 else 0.0
    except: slope=0.0
    try: vtrend=float(np.polyfit(range(min(4,len(vp))),vp[:min(4,len(vp))],1)[0]) if len(vp)>=2 else 0.0
    except: vtrend=0.0
    mech=np.array([cah/max(mil,1)*1000, imb/max(float(ic.mean()),0.01), slope, vtrend, float(vp.std()), 0.0])
    soh=max(0.5,min(1.0, 1.0-(mil/max(max_mileage,1))*0.15-min(imb,0.2)*1.5-lab*0.10+min(cah,5)/5*0.05))
    return raw, mech, soh, int(meta["car"])

def load_lu(n=None, data_dir=None, label_csv=None):
    data_dir = Path(data_dir).resolve() if data_dir is not None else DATA_DIR
    label_csv = Path(label_csv).resolve() if label_csv is not None else LABEL_CSV
    labels=pd.read_csv(label_csv); lmap=dict(zip(labels["car"],labels["label"]))
    pkls=sorted(data_dir.glob("*.pkl"),key=lambda x:int(x.stem))
    if n is None or n >= len(pkls):
        indices=list(range(len(pkls)))
    else:
        random.seed(42); indices=sorted(random.sample(range(len(pkls)),n))
    metas=[]
    for idx in indices:
        _,m=load_pkl(str(pkls[idx])); m["label"]=lmap.get(int(m["car"]),0); metas.append(m)
    mils=[float(m.get("mileage",0)) for m in metas]
    cars=sorted(set(int(m["car"]) for m in metas)); random.seed(42); random.shuffle(cars)
    nt=int(len(cars)*0.7); nv=int(len(cars)*0.15)
    tr_c=set(cars[:nt]); va_c=set(cars[nt:nt+nv]); te_c=set(cars[nt+nv:])
    mm=max(mils[i] for i,m in enumerate(metas) if int(m["car"]) in tr_c) or 1.0
    Xr,Xm,Y,C=[],[],[],[]
    for i,idx in enumerate(indices):
        arr,_=load_pkl(str(pkls[idx])); r,m,s,c=extract_features(arr,metas[i],mm)
        Xr.append(r);Xm.append(m);Y.append(s);C.append(c)
    Xr=np.array(Xr);Xm=np.array(Xm);Y=np.array(Y);Ca=np.array(C)
    Xh=np.hstack([Xr,Xm])
    tr=np.array([c in tr_c for c in Ca]); va=np.array([c in va_c for c in Ca]); te=np.array([c in te_c for c in Ca])
    return Xh,Xr,Xm,Y,tr,va,te,mm

def load_liu(csv_path=None):
    csv_path = Path(csv_path).resolve() if csv_path is not None else LIU_CSV
    liu=pd.read_csv(csv_path); ch=liu[liu["chargestatus"]==1].copy().sort_values("terminaltime")
    ts=ch["terminaltime"].values; gaps=np.where(np.diff(ts)>300)[0]+1
    starts=np.concatenate([[0],gaps]); ends=np.concatenate([gaps,[len(ts)]])
    Xr,Xm=[],[]
    for s,e in zip(starts,ends):
        if e-s<20: continue
        seg=ch.iloc[s:min(s+128,e)]
        v=seg["totalvoltage"].values; ic=np.abs(seg["totalcurrent"].values); soc=seg["soc"].values
        tx=seg["maxtemperaturevalue"].values; tn=seg["mintemperaturevalue"].values
        vx=seg["maxvoltagebattery"].values/1000.0; vn=seg["minvoltagebattery"].values/1000.0
        odo=seg["totalodometer"].values.astype(float); mil=float(odo.max())*(1000 if odo.max()<1000 else 1)
        n=len(seg); dt=np.ones(max(n-1,1)); cah=float(ic[:-1].dot(dt)/3600) if n>1 else 0
        raw=np.array([float(n),float(soc[0]),float(soc[-1]),float(soc[-1]-soc[0]),mil,
            float(ic.mean()),float(ic.max()),float(v.mean()),float(v.max()),float(v.mean()/96),
            float(vx.max()-vn.min()),float((tx+tn).mean()/2),float(tx.max()-tn.min()),float((vx-vn).max()),cah])
        mech=np.array([cah/max(mil,1)*1000, float((vx-vn).max())/max(float(ic.mean()),0.01), 0,0,float(v.std()),0])
        Xr.append(raw); Xm.append(mech)
    return np.array(Xr),np.array(Xm)

# ── Feature selection ──
def feat_select(X,y,thr=0.005):
    rf=RandomForestRegressor(n_estimators=200,max_depth=8,random_state=42)
    sc=StandardScaler(); rf.fit(sc.fit_transform(X),y)
    return rf.feature_importances_>=thr

# ── Torch model builders ──
def build_cnn(n):
    return nn.Sequential(nn.Unflatten(1,(1,n)),nn.Conv1d(1,32,3,padding=1),nn.ReLU(),nn.BatchNorm1d(32),
        nn.Conv1d(32,64,3,padding=1),nn.ReLU(),nn.BatchNorm1d(64),nn.AdaptiveAvgPool1d(1),nn.Flatten(),
        nn.Linear(64,32),nn.ReLU(),nn.Dropout(0.2),nn.Linear(32,1))
def build_rnn(n):
    class R(nn.Module):
        def __init__(self): super().__init__(); self.r=nn.RNN(1,64,batch_first=True,num_layers=2,dropout=0.1); self.f=nn.Sequential(nn.Linear(64,32),nn.ReLU(),nn.Linear(32,1))
        def forward(self,x): _,h=self.r(x.unsqueeze(-1)); return self.f(h[-1])
    return R()
def build_lstm(n):
    class L(nn.Module):
        def __init__(self): super().__init__(); self.l=nn.LSTM(1,64,batch_first=True,num_layers=2,dropout=0.1); self.f=nn.Sequential(nn.Linear(64,32),nn.ReLU(),nn.Linear(32,1))
        def forward(self,x): _,(h,_)=self.l(x.unsqueeze(-1)); return self.f(h[-1])
    return L()
def build_resnet(n):
    class B(nn.Module):
        def __init__(self,d): super().__init__(); self.n=nn.Sequential(nn.Linear(d,d),nn.ReLU(),nn.Linear(d,d)); self.a=nn.ReLU()
        def forward(self,x): return self.a(self.n(x)+x)
    class R(nn.Module):
        def __init__(self):
            super().__init__()
            self.a=nn.Sequential(nn.Linear(n,64),nn.ReLU(),B(64),B(64))
            self.b=nn.Sequential(nn.Linear(n,32),nn.ReLU(),B(32))
            self.c=nn.Sequential(nn.Linear(n,32),nn.ReLU(),B(32))
            self.f=nn.Sequential(nn.Linear(128,64),nn.ReLU(),nn.Dropout(0.2),nn.Linear(64,1))
        def forward(self,x): return self.f(torch.cat([self.a(x),self.b(x),self.c(x)],dim=-1))
    return R()
def build_mm(n):
    class M(nn.Module):
        def __init__(self):
            super().__init__()
            self.v=nn.Sequential(nn.Linear(n,64),nn.ReLU(),nn.Linear(64,32),nn.ReLU())
            self.i=nn.Sequential(nn.Linear(n,32),nn.ReLU(),nn.Linear(32,16),nn.ReLU())
            self.t=nn.Sequential(nn.Linear(n,32),nn.ReLU(),nn.Linear(32,16),nn.ReLU())
            self.f=nn.Sequential(nn.Linear(64,32),nn.ReLU(),nn.Dropout(0.2),nn.Linear(32,1))
        def forward(self,x): return self.f(torch.cat([self.v(x),self.i(x),self.t(x)],dim=-1))
    return M()

# ── Train/predict helpers ──
def train_sk(cls,Xtr,ytr,**kw):
    sc=StandardScaler(); Xs=sc.fit_transform(Xtr); m=cls(**kw); m.fit(Xs,ytr); return m,sc
def pred_sk(m,sc,X): return m.predict(sc.transform(X)).clip(0.5,1.0)

def train_torch(bfn,Xtr,ytr,ep=200,ne=3,lr=1e-3):
    sc=StandardScaler(); Xs=sc.fit_transform(Xtr); ms=[]
    for s in range(ne):
        torch.manual_seed(s);np.random.seed(s); m=bfn(Xtr.shape[1])
        o=torch.optim.Adam(m.parameters(),lr=lr,weight_decay=1e-4)
        Xt=torch.tensor(Xs,dtype=torch.float32); yt=torch.tensor(ytr,dtype=torch.float32).unsqueeze(-1)
        m.train()
        for _ in range(ep): o.zero_grad(); nn.MSELoss()(m(Xt),yt).backward(); o.step()
        ms.append(m)
    return ms,sc

def pred_torch(ms,sc,X):
    Xt=torch.tensor(sc.transform(X),dtype=torch.float32); ps=[]
    for m in ms:
        m.eval()
        with torch.no_grad(): ps.append(m(Xt).squeeze(-1).numpy())
    return np.mean(ps,axis=0).clip(0.5,1.0)

def metrics(yt,yp):
    ae=np.abs(yp-yt); return {"mape":float(np.mean(ae/np.maximum(yt,1e-6)))*100,
        "rmse":float(np.sqrt(np.mean(ae**2))), "max_ae":float(ae.max())}

def train_saber(cls, Xh_tr, Xh_va, Xr_tr, Xr_va, Xm_tr, Xm_va, y_tr, y_va, sel, **kw):
    """Train 3-head SABER ensemble via ThreeHeadPredictionSkill. Returns (predict_fn, train_time)."""
    from batteryclaw.prediction_skill import ThreeHeadPredictionSkill
    t0=time.time()
    skill = ThreeHeadPredictionSkill(backbone_cls=cls, backbone_params=kw)
    skill.fit(Xh_tr, Xr_tr, Xm_tr, y_tr, Xh_va, Xr_va, Xm_va, y_va, sel)
    tt=time.time()-t0
    def predict(Xh_te, Xr_te, Xm_te):
        y_pred, _, _ = skill.predict(Xh_te, Xr_te, Xm_te)
        return y_pred
    return predict, tt

def time_audit(n=2):
    """Time LLM audit calls."""
    try:
        from batteryclaw.audit_agent import run_audit_agent
        ep={"schema_version":"batteryclaw-evidence-v1","algorithm_family":"rf","capacity_soh":0.92,"energy_soh":0.89,
            "prediction_interval":[0.88,0.96],"health_grade":"A","risk_label":"LOW",
            "present_state_confidence":"HIGH","attribution_confidence":"MEDIUM","prognosis_confidence":"LOW",
            "aleatoric_uncertainty":0.01,"epistemic_uncertainty":0.02,"data_quality_score":0.85,
            "physical_attribution":[{"rank":1,"feature":"odometer_end_km","importance":0.35,"description":"High mileage"}],
            "dominant_attributed_feature":{"feature_name":"odometer_end_km","sensitivity_effect_on_soh":-0.05,
                "attribution_rank":1,"attribution_confidence":0.8,"dominant_drivers":[{"feature":"odometer_end_km","effect":-0.05}]},
            "soh_change_event":{"previous_soh":0.91,"current_soh":0.92,"delta_capacity_soh":0.01},
            "quality_flags":[],"triggered_thresholds":[],"metadata_availability":{"bms_software_version":"unavailable","balancing_state":"unavailable"},
            "protocol_binding":{"protocol_id":"CC-CV_25C_20-80SOC","voltage_window":"[3.7, 4.2] V",
                "temperature_band":"[15, 35] C","observed_peak_temperature":28.0,"applicability_status":"In Protocol"},
            "input_segment_metadata":{"vehicle_id":"car_1","assessment_timestamp":"2026-03-27T10:00:00"},
            "mechanism_model_outputs":{"internal_resistance_mohm":0.5,"capacity_fade_rate_pct_per_10kkm":-0.68,
                "energy_computed_wh":3500,"energy_nominal_wh":3700},
            "future_band":{"projected_soh_range":[0.88,0.93],"projection_horizon":"next 10 charging events"}}
        times=[]
        for i in range(n):
            t0=time.time(); run_audit_agent(ep,"ok"); times.append(time.time()-t0)
        return round(np.mean(times),2)
    except: return None

# ══════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════
def main():
    t_total=time.time()
    print("="*110)
    print("SABER Full Timed Benchmark — Source + Cross-Dataset, All Models + XGBoost")
    print("="*110, flush=True)

    # ── Load ──
    sample_limit_raw = os.environ.get("BATTERYCLAW_N_SAMPLES", "").strip()
    sample_limit = int(sample_limit_raw) if sample_limit_raw else None
    t0=time.time(); Xh,Xr,Xm,Y,tr,va,te,mm=load_lu(sample_limit); load_lu_t=time.time()-t0
    sel=feat_select(Xh[tr],Y[tr]); nsel=int(sel.sum())
    print(f"\n[Lu] {tr.sum()} train / {va.sum()} val / {te.sum()} test | {nsel}/21 features | {load_lu_t:.1f}s", flush=True)

    t0=time.time(); Xlr,Xlm=load_liu(); Xlh=np.hstack([Xlr,Xlm]); load_liu_t=time.time()-t0
    print(f"[Liu] {len(Xlr)} segments | {load_liu_t:.1f}s", flush=True)

    # ── Define all models ──
    STANDALONE_SK = [
        ("SVR", SVR, {"kernel":"rbf","C":50,"epsilon":0.002}),
        ("Random Forest", RandomForestRegressor, {"n_estimators":500,"max_depth":12,"min_samples_leaf":2,"random_state":42}),
        ("GPR", GaussianProcessRegressor, {"kernel":ConstantKernel(1.0)*RBF(1.0)+WhiteKernel(0.01),"n_restarts_optimizer":3,"alpha":1e-6}),
    ]
    STANDALONE_XGB = (
        "XGBoost",
        XGBRegressor,
        {"n_estimators":500,"max_depth":6,"learning_rate":0.03,"subsample":0.8,"colsample_bytree":0.8,"random_state":42,"verbosity":0},
    )
    STANDALONE_TORCH = [
        ("CNN", build_cnn, 200), ("RNN", build_rnn, 200), ("LSTM", build_lstm, 200),
        ("3-Modal ResNet", build_resnet, 300), ("Multi-modal (Liu)", build_mm, 200),
    ]
    SABER_CONFIGS = [
        ("SVR (SABER)", SVR, {"kernel":"rbf","C":50,"epsilon":0.002}),
        ("RF (SABER)", RandomForestRegressor, {"n_estimators":500,"max_depth":12,"min_samples_leaf":2,"random_state":42}),
        ("GB (SABER)", GradientBoostingRegressor, {"n_estimators":500,"max_depth":4,"learning_rate":0.03,"min_samples_leaf":3,"random_state":42}),
        ("XGB (SABER)", XGBRegressor, {"n_estimators":500,"max_depth":6,"learning_rate":0.03,"subsample":0.8,"colsample_bytree":0.8,"random_state":42,"verbosity":0}),
        ("GPR (SABER)", GaussianProcessRegressor, {"kernel":ConstantKernel(1.0)*RBF(1.0)+WhiteKernel(0.01),"n_restarts_optimizer":3,"alpha":1e-6}),
    ]

    results = []

    # ══ SOURCE BENCHMARK ══
    print(f"\n{'='*110}")
    print("PART 1: SOURCE BENCHMARK (Lu train → Lu test)")
    print(f"{'='*110}", flush=True)

    # Standalone sklearn
    for name,cls,kw in STANDALONE_SK:
        t0=time.time(); m,sc=train_sk(cls,Xr[tr],Y[tr],**kw); train_t=time.time()-t0
        t0=time.time(); p=pred_sk(m,sc,Xr[te]); pred_t=time.time()-t0
        mt=metrics(Y[te],p)
        # Cross predict
        t0=time.time(); p_liu=pred_sk(m,sc,Xlr); pred_liu_t=time.time()-t0
        results.append({"name":name,"fw":"Standalone","train_s":round(train_t,3),
            "src_predict_s":round(pred_t,4),"src_mape":round(mt["mape"],4),"src_rmse":round(mt["rmse"],6),
            "cross_predict_s":round(pred_liu_t,4),"cross_mean":round(float(p_liu.mean()),4),
            "cross_std":round(float(p_liu.std()),4),"cross_collapse":bool(p_liu.std()<0.001)})
        c="⚠️" if p_liu.std()<0.001 else ""
        print(f"  {name:<25} train={train_t:.3f}s src_pred={pred_t:.4f}s MAPE={mt['mape']:.4f}% cross_pred={pred_liu_t:.4f}s cross_std={p_liu.std():.4f} {c}", flush=True)

    # Standalone torch
    for name,bfn,ep in STANDALONE_TORCH:
        t0=time.time(); ms,sc=train_torch(bfn,Xr[tr],Y[tr],ep=ep); train_t=time.time()-t0
        t0=time.time(); p=pred_torch(ms,sc,Xr[te]); pred_t=time.time()-t0
        mt=metrics(Y[te],p)
        t0=time.time(); p_liu=pred_torch(ms,sc,Xlr); pred_liu_t=time.time()-t0
        results.append({"name":name,"fw":"Standalone","train_s":round(train_t,3),
            "src_predict_s":round(pred_t,4),"src_mape":round(mt["mape"],4),"src_rmse":round(mt["rmse"],6),
            "cross_predict_s":round(pred_liu_t,4),"cross_mean":round(float(p_liu.mean()),4),
            "cross_std":round(float(p_liu.std()),4),"cross_collapse":bool(p_liu.std()<0.001)})
        c="⚠️" if p_liu.std()<0.001 else ""
        print(f"  {name:<25} train={train_t:.3f}s src_pred={pred_t:.4f}s MAPE={mt['mape']:.4f}% cross_pred={pred_liu_t:.4f}s cross_std={p_liu.std():.4f} {c}", flush=True)

    # SABER models
    for name,cls,kw in SABER_CONFIGS:
        pfn,train_t=train_saber(cls,Xh[tr],Xh[va],Xr[tr],Xr[va],Xm[tr],Xm[va],Y[tr],Y[va],sel,**kw)
        t0=time.time(); p=pfn(Xh[te],Xr[te],Xm[te]); pred_t=time.time()-t0
        mt=metrics(Y[te],p)
        t0=time.time(); p_liu=pfn(Xlh,Xlr,Xlm); pred_liu_t=time.time()-t0
        results.append({"name":name,"fw":"SABER (ours)","train_s":round(train_t,3),
            "src_predict_s":round(pred_t,4),"src_mape":round(mt["mape"],4),"src_rmse":round(mt["rmse"],6),
            "cross_predict_s":round(pred_liu_t,4),"cross_mean":round(float(p_liu.mean()),4),
            "cross_std":round(float(p_liu.std()),4),"cross_collapse":bool(p_liu.std()<0.001)})
        c="⚠️" if p_liu.std()<0.001 else ""
        print(f"  {name:<25} train={train_t:.3f}s src_pred={pred_t:.4f}s MAPE={mt['mape']:.4f}% cross_pred={pred_liu_t:.4f}s cross_std={p_liu.std():.4f} {c}", flush=True)

    # Run standalone XGBoost last to avoid libomp/runtime conflicts with the torch models above.
    name, cls, kw = STANDALONE_XGB
    t0=time.time(); m,sc=train_sk(cls,Xr[tr],Y[tr],**kw); train_t=time.time()-t0
    t0=time.time(); p=pred_sk(m,sc,Xr[te]); pred_t=time.time()-t0
    mt=metrics(Y[te],p)
    t0=time.time(); p_liu=pred_sk(m,sc,Xlr); pred_liu_t=time.time()-t0
    results.append({"name":name,"fw":"Standalone","train_s":round(train_t,3),
        "src_predict_s":round(pred_t,4),"src_mape":round(mt["mape"],4),"src_rmse":round(mt["rmse"],6),
        "cross_predict_s":round(pred_liu_t,4),"cross_mean":round(float(p_liu.mean()),4),
        "cross_std":round(float(p_liu.std()),4),"cross_collapse":bool(p_liu.std()<0.001)})
    c="⚠️" if p_liu.std()<0.001 else ""
    print(f"  {name:<25} train={train_t:.3f}s src_pred={pred_t:.4f}s MAPE={mt['mape']:.4f}% cross_pred={pred_liu_t:.4f}s cross_std={p_liu.std():.4f} {c}", flush=True)

    # ══ LLM AUDIT TIMING ══
    print(f"\n{'='*110}")
    print("PART 2: LLM AUDIT TIMING (2 reports per SABER model)")
    print(f"{'='*110}", flush=True)

    audit_times = {}
    for r in results:
        if "(SABER)" in r["name"]:
            at=time_audit(2)
            audit_times[r["name"]]=at
            if at: print(f"  {r['name']:<25} {at:.2f}s/report", flush=True)
            else: print(f"  {r['name']:<25} FAILED", flush=True)
        else:
            audit_times[r["name"]]="N/A"

    # ══ FINAL TABLES ══
    print(f"\n{'='*130}")
    print("COMPLETE TIMING TABLE — All Models, Source + Cross-Dataset")
    print(f"{'='*130}")
    print(f"{'Model':<25} {'Framework':<14} {'Train(s)':<10} {'Src Pred(s)':<13} {'Src MAPE%':<11} {'Src RMSE':<11} {'Cross Pred(s)':<14} {'Cross Mean':<12} {'Cross Std':<11} {'Audit/rep(s)':<13} {'Collapse':<10}")
    print("-"*130)
    for r in results:
        at=audit_times.get(r["name"],"N/A")
        ats=f"{at:.2f}" if isinstance(at,(int,float)) and at else "N/A"
        cc="⚠️ YES" if r["cross_collapse"] else "No"
        print(f"{r['name']:<25} {r['fw']:<14} {r['train_s']:<10.3f} {r['src_predict_s']:<13.4f} {r['src_mape']:<11.4f} {r['src_rmse']:<11.6f} {r['cross_predict_s']:<14.4f} {r['cross_mean']:<12.4f} {r['cross_std']:<11.4f} {ats:<13} {cc}")

    # Save
    out=Path("results/timing"); out.mkdir(parents=True,exist_ok=True)
    for r in results: r["audit_per_report_s"]=audit_times.get(r["name"])
    (out/"full_timing.json").write_text(json.dumps({"models":results,"load_lu_s":round(load_lu_t,2),"load_liu_s":round(load_liu_t,2),"n_liu":len(Xlr),"total_s":round(time.time()-t_total,1)},indent=2,default=str))
    print(f"\nSaved to results/timing/full_timing.json")
    print(f"Total runtime: {(time.time()-t_total)/60:.1f} minutes")

if __name__=="__main__":
    main()
