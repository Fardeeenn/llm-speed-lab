import json
from pathlib import Path
import streamlit as st

from benchmark import (
    MODELS,
    QUESTIONS_FILE,
    get_memory_snapshot,
    query_model,
    score_answer,
)

st.set_page_config(page_title="LLM Speed Lab — Race", layout="wide")

if "lane_a" not in st.session_state:
    st.session_state.lane_a = {"status": "Waiting", "result": None}
if "lane_b" not in st.session_state:
    st.session_state.lane_b = {"status": "Waiting", "result": None}


def run_lane(lane_key: str, model: str, prompt: str, question_id: int | None) -> None:
    st.session_state[lane_key]["status"] = "Running"
    answer, ttft, total_time = query_model(model, prompt)
    mem = get_memory_snapshot(model)
    score = score_answer(question_id, answer) if question_id is not None else None
    st.session_state[lane_key] = {
        "status": "Done",
        "result": {
            "model": model,
            "ttft_s": round(ttft, 3),
            "total_time_s": round(total_time, 3),
            "memory_proc": mem,
            "score": score,
            "answer": answer,
        },
    }


def render_race_summary(res_a: dict | None, res_b: dict | None) -> tuple[str | None, str | None]:
    if not res_a or not res_b:
        return None, None

    total_diff = res_a["total_time_s"] - res_b["total_time_s"]
    if abs(total_diff) < 0.001:
        total_winner = None
        st.info(f"Tie on total time ({res_a['total_time_s']:.3f}s)")
    elif total_diff < 0:
        total_winner = "lane_a"
        st.success(
            f"Winner (Total Time): **Lane A ({res_a['model']})** — "
            f"{abs(total_diff):.3f}s faster than Lane B"
        )
    else:
        total_winner = "lane_b"
        st.success(
            f"Winner (Total Time): **Lane B ({res_b['model']})** — "
            f"{total_diff:.3f}s faster than Lane A"
        )

    ttft_diff = res_a["ttft_s"] - res_b["ttft_s"]
    if abs(ttft_diff) < 0.001:
        ttft_winner = None
    elif ttft_diff < 0:
        ttft_winner = "lane_a"
        st.caption(f"Fastest TTFT: Lane A ({res_a['ttft_s']:.3f}s vs {res_b['ttft_s']:.3f}s)")
    else:
        ttft_winner = "lane_b"
        st.caption(f"Fastest TTFT: Lane B ({res_b['ttft_s']:.3f}s vs {res_a['ttft_s']:.3f}s)")

    return total_winner, ttft_winner


st.title("LLM Speed Lab — Sequential Race")

questions = json.loads(Path(QUESTIONS_FILE).read_text(encoding="utf-8"))
options = {f"Q{q['id']} ({q['difficulty']}): {q['prompt'][:45]}...": q for q in questions}
options["Custom prompt"] = None

selected_label = st.selectbox("Prompt", list(options.keys()))
selected_q = options[selected_label]
prompt = st.text_area(
    "Prompt text",
    value=selected_q["prompt"] if selected_q else "",
    height=90,
)

col_ctrl_a, col_ctrl_b = st.columns(2)
with col_ctrl_a:
    model_a = st.selectbox("Lane A Model", MODELS, index=0)
with col_ctrl_b:
    model_b = st.selectbox("Lane B Model", MODELS, index=min(1, len(MODELS) - 1))

start_race = st.button("Start Race", type="primary")

if start_race and prompt.strip():
    st.session_state.lane_a = {"status": "Waiting", "result": None}
    st.session_state.lane_b = {"status": "Waiting", "result": None}
    qid = selected_q["id"] if selected_q else None

    with st.status("Racing sequentially (Lane A → Lane B)...", expanded=True) as status_box:
        status_box.write("Lane A: Running | Lane B: Waiting")
        run_lane("lane_a", model_a, prompt, qid)

        status_box.write("Lane A: Done | Lane B: Running")
        run_lane("lane_b", model_b, prompt, qid)

        status_box.update(label="Race complete", state="complete", expanded=False)

res_a = st.session_state["lane_a"]["result"]
res_b = st.session_state["lane_b"]["result"]
total_winner, _ = render_race_summary(res_a, res_b)

col_a, col_b = st.columns(2)
for col, key, other_key in (
    (col_a, "lane_a", "lane_b"),
    (col_b, "lane_b", "lane_a"),
):
    lane = st.session_state[key]
    other_res = st.session_state[other_key]["result"]
    res = lane["result"]

    with col:
        badge = " 🏆 WINNER" if total_winner == key else ""
        st.subheader(f"{key.replace('_', ' ').title()} — {lane['status']}{badge}")
        if res:
            ttft_delta = (
                f"{res['ttft_s'] - other_res['ttft_s']:+.3f}s vs other"
                if other_res
                else None
            )
            total_delta = (
                f"{res['total_time_s'] - other_res['total_time_s']:+.3f}s vs other"
                if other_res
                else None
            )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("TTFT (s)", res["ttft_s"], delta=ttft_delta, delta_color="inverse")
            m2.metric("Total (s)", res["total_time_s"], delta=total_delta, delta_color="inverse")
            m3.metric("Memory", res["memory_proc"])
            m4.metric("Score", "-" if res["score"] is None else res["score"])
            st.write(res["answer"])