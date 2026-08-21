from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from ethics_agent import analyze
from ethics_agent import llm, kb
from ethics_agent.audit import AUDIT_LOG, append_log, clear_log, load_log

st.set_page_config(page_title="Ethics AI Agent", layout="wide", page_icon=None)

RISK_META = {  # level -> (icon, streamlit box, css colour)
    "Red Flag": ("🚩", "error", "darkred"),
    "High": ("🔴", "error", "red"),
    "Medium": ("🟠", "warning", "orange"),
    "Low": ("🟢", "success", "green"),
    "Neutral": ("⚪", "info", "gray"),
}
RISK_ORDER = list(RISK_META)

T = {
    "tr": dict(title="Ethics AI Agent", subtitle="Hediye & Çıkar Çatışması Risk Önceliklendirici",
               emp="Çalışan Bilgileri", name="Ad Soyad", dept="Departman", stmt="Beyan",
               ph="Örn: Tedarikçiden 5.000 TL değerinde hediye çeki aldım...", analyze="Analiz Et",
               loading="Kurallar ve AI kontrol ediliyor...", result="Analiz Sonucu", summary="Özet",
               findings="Kriter Bazlı Bulgular", policies="Dayanak politika maddeleri", flags="Bayraklar", ai="AI Gerekçesi",
               admin="Yönetici Paneli", nodata="Henüz beyan girilmedi.", csv="Raporu İndir (CSV)", clear="Kayıtları temizle",
               need_name="Lütfen ad soyad girin.", llm_off="AI katmanı kapalı — yalnızca kural motoru çalışıyor",
               depts=["İK", "Satınalma", "IT", "Finans", "Hukuk", "Operasyon", "Diğer"]),
    "en": dict(title="Ethics AI Agent", subtitle="Gift & Conflict Risk Prioritizer",
               emp="Employee", name="Full name", dept="Department", stmt="Declaration",
               ph="e.g. Received a gift card worth ₺5,000 from a supplier...", analyze="Analyze",
               loading="Checking rules and AI...", result="Result", summary="Summary",
               findings="Findings by criterion", policies="Supporting policy clauses", flags="Flags", ai="AI justification",
               admin="Admin panel", nodata="No declarations yet.", csv="Download report (CSV)", clear="Clear log",
               need_name="Please enter a name.", llm_off="AI layer offline — rule engine only",
               depts=["HR", "Procurement", "IT", "Finance", "Legal", "Operations", "Other"]),
    "az": dict(title="Etika AI Agent", subtitle="Hədiyyə və Maraq Toqquşması Risk Prioritetləşdirici",
               emp="İşçi", name="Ad Soyad", dept="Şöbə", stmt="Bəyan",
               ph="Məs: Tədarükçüdən 5.000 TL dəyərində hədiyyə kartı aldım...", analyze="Təhlil Et",
               loading="Qaydalar və AI yoxlanılır...", result="Nəticə", summary="Xülasə",
               findings="Meyar üzrə tapıntılar", policies="Əsas siyasət maddələri", flags="Bayraqlar", ai="AI əsaslandırması",
               admin="İdarə paneli", nodata="Hələ bəyan yoxdur.", csv="Hesabatı yüklə (CSV)", clear="Qeydləri təmizlə",
               need_name="Zəhmət olmasa ad daxil edin.", llm_off="AI qatı bağlıdır — yalnız qayda mühərriki",
               depts=["Kadrlar", "Satınalma", "IT", "Maliyyə", "Hüquq", "Əməliyyat", "Digər"]),
}

st.session_state.setdefault("lang", "tr")
if "history" not in st.session_state:
    st.session_state["history"] = load_log()   # persisted across restarts
t = T[st.session_state["lang"]]

# ---------------- Sidebar ----------------
with st.sidebar:
    FLAGS = {"tr": "🇹🇷", "en": "🇬🇧", "az": "🇦🇿"}
    picked = st.segmented_control(
        "lang", options=list(FLAGS), format_func=FLAGS.get,
        default=st.session_state["lang"], label_visibility="collapsed", key="lang_pick",
    )
    if picked and picked != st.session_state["lang"]:
        st.session_state["lang"] = picked
        st.rerun()

    st.header(t["emp"])
    emp_name = st.text_input(t["name"])
    emp_dept = st.selectbox(t["dept"], t["depts"])
    st.header(t["stmt"])
    text = st.text_area("", height=110, placeholder=t["ph"], label_visibility="collapsed")
    go = st.button(t["analyze"], type="primary")
    status_box = st.empty()   # filled at the end of the run so quota/fallback changes show up
    st.caption("KB: " + kb.status())

# ---------------- Header ----------------
st.title(t["title"])
st.caption(t["subtitle"])

# ---------------- Analysis ----------------
if go:
    if not emp_name:
        st.warning(t["need_name"])
    elif text.strip():
        with st.spinner(t["loading"]):
            a = analyze(text)
            policies = kb.search(text, k=4) if a.category != "Neutral" or kb.available() else []
            ai = llm.enrich(text, a, st.session_state["lang"], policies)
            category = ai["category"] if ai and ai.get("category") else a.category
            summary = ai["summary"] if ai and ai.get("summary") else a.summary

        icon, box, _ = RISK_META[a.risk_level]
        st.subheader(t["result"])
        getattr(st, box)(f"{icon} **{a.risk_level.upper()}** — {category}")

        left, right = st.columns([3, 2])
        with left:
            st.markdown(f"**{t['summary']}**")
            st.info(summary)
            if ai and ai.get("justification"):
                st.markdown(f"**{t['ai']}**")
                for j in ai["justification"]:
                    st.markdown(f"- {j}")
                if ai.get("provider"):
                    st.caption(f"via {ai['provider']}")
                if ai.get("note"):
                    st.caption(ai["note"])
                if ai.get("category_changed"):
                    st.caption(f"AI overrode engine category {a.category} → {category}")
        with right:
            st.markdown(f"**{t['flags']}**")
            if a.flags:
                for f in a.flags:
                    st.markdown(f"- 🚩 {f}")
            else:
                st.markdown("- ✅ —")

        if policies:
            with st.expander(f"{t['policies']} ({len(policies)})"):
                for p in policies:
                    st.markdown(f"**{p['id']} — {p['title']}** · _{p['doc']}_ · sim {p['score']:.2f}")
                    st.caption(p["text"])

        if a.findings:
            st.markdown(f"**{t['findings']}**")
            st.dataframe(pd.DataFrame([{
                "Kriter": f"{f.criterion}. {f.title}", "Seviye": f.level,
                "Kanıt": f.evidence, "Açıklama": f.reason} for f in a.findings]),
                use_container_width=True, hide_index=True)

        row = {
            "Zaman": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "Çalışan": emp_name, "Departman": emp_dept, "Beyan": text,
            "Kategori": category, "Risk": a.risk_level,
            "Bayraklar": " | ".join(a.flags) or "-",
            "Kriterler": ", ".join(f"{f.criterion}:{f.level}" for f in a.findings) or "-",
            "Politika": ", ".join(p["id"] for p in policies) or "-",
            "Özet": summary,
        }
        st.session_state["history"].append(row)
        append_log(row)

# ---------------- Dashboard ----------------
st.divider()
st.header(t["admin"])
hist = st.session_state["history"]
if not hist:
    st.info(t["nodata"])
else:
    df = pd.DataFrame(hist)
    m = st.columns(5)
    m[0].metric("Toplam", len(df))
    for i, lvl in enumerate(["Red Flag", "High", "Medium"], start=1):
        m[i].metric(lvl, int((df["Risk"] == lvl).sum()))
    m[4].metric("Departman", df["Departman"].nunique())

    c1, c2 = st.columns(2)
    c1.subheader("Risk dağılımı")
    risk_df = (df["Risk"].value_counts().reindex(RISK_ORDER, fill_value=0)
               .rename_axis("Risk").reset_index(name="Adet"))
    c1.altair_chart(
        alt.Chart(risk_df).mark_bar().encode(
            x=alt.X("Risk:N", sort=RISK_ORDER, axis=alt.Axis(labelAngle=0, title=None)),
            y=alt.Y("Adet:Q", axis=alt.Axis(tickMinStep=1, title=None)),
            color=alt.Color("Risk:N", legend=None, scale=alt.Scale(
                domain=RISK_ORDER, range=["#8b0000", "#e53935", "#fb8c00", "#43a047", "#9e9e9e"])),
            tooltip=["Risk", "Adet"],
        ).properties(height=260),
        use_container_width=True,
    )
    c2.subheader("Departman bazlı")
    c2.bar_chart(df["Departman"].value_counts())

    # Priority queue: most severe first
    st.subheader("Audit log (öncelik sırasına göre)")
    df["_r"] = df["Risk"].map(RISK_ORDER.index)
    df = df.sort_values(["_r", "Zaman"], ascending=[True, False]).drop(columns="_r")  # Red Flag first
    st.dataframe(df.style.map(lambda v: f"color:{RISK_META.get(v, RISK_META['Neutral'])[2]};font-weight:bold",
                              subset=["Risk"]), use_container_width=True, hide_index=True)
    c_dl, c_clr = st.columns([1, 5])
    c_dl.download_button(t["csv"], df.to_csv(index=False).encode("utf-8"), "audit_log.csv", "text/csv")
    if c_clr.button(t["clear"]):
        clear_log()
        st.session_state["history"] = []
        st.rerun()

# Sidebar status — rendered last so a provider fallback during this run is reflected.
status_box.caption(("🤖 LLM: " + llm.status()) if llm.available() else "⚙️ " + t["llm_off"])
