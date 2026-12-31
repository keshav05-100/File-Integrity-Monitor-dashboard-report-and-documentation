"""Live dashboard.  Run:  streamlit run dashboard.py"""
import pandas as pd
import streamlit as st

import hash_monitor as hm
import report

COLOURS = {"ADDED": "#2e7d32", "MODIFIED": "#e08a00", "DELETED": "#c62828",
           "UNREADABLE": "#7b1fa2", "SCAN FAILED": "#455a64"}

st.set_page_config(page_title="File integrity monitor")
st.title("File integrity monitor")


@st.fragment(run_every="3s")
def view():
    events = report.parse_log(hm.LOG_FILE)
    current = report.status()
    headline = current[0]
    show = {"OK": st.success, "CHANGED": st.error}.get(headline.split(":")[0].split()[0],
                                                      st.warning)
    show(headline)

    df = pd.DataFrame(events, columns=["time", "type", "file"])
    counts = df["type"].value_counts()
    for column, kind in zip(st.columns(4), list(COLOURS)[:4]):
        column.metric(kind.title(), int(counts.get(kind, 0)))

    if df.empty:
        st.info("No events yet. Run: python3 hash_monitor.py watch")
    else:
        st.subheader("Timeline")
        times = pd.to_datetime(df["time"])
        span = times.max() - times.min()
        step = "10s" if span < pd.Timedelta("10min") else (
            "1min" if span < pd.Timedelta("6h") else "1h")
        table = df.groupby([times.dt.floor(step), "type"]).size().unstack(fill_value=0)
        table.index = table.index.strftime("%d %b %H:%M:%S")
        st.bar_chart(table, color=[COLOURS[k] for k in table.columns], y_label="events")

        st.subheader("Latest changes")
        st.dataframe(df.iloc[::-1].head(20), hide_index=True, width="stretch")

    st.download_button("Download integrity report", report.build_report(events, current),
                       "integrity_report.md", "text/markdown")


view()
