from __future__ import annotations

import plotly.io as pio
import streamlit as st


def apply_theme() -> None:
    pio.templates.default = "plotly_dark"
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap');

        :root {
            --qros-bg: #05070b;
            --qros-ink: #e9edf5;
            --qros-muted: #8792a8;
            --qros-faint: #5f6b80;
            --qros-panel: rgba(11, 16, 26, 0.88);
            --qros-card: rgba(15, 22, 34, 0.86);
            --qros-card-strong: rgba(21, 31, 48, 0.92);
            --qros-border: rgba(184, 197, 221, 0.14);
            --qros-border-strong: rgba(184, 197, 221, 0.24);
            --qros-blue: #7dd3fc;
            --qros-cyan: #5eead4;
            --qros-violet: #a78bfa;
            --qros-amber: #fbbf24;
            --qros-green: #4ade80;
            --qros-red: #fb7185;
            --qros-shadow: 0 24px 70px rgba(0, 0, 0, 0.42);
            --qros-radius: 18px;
            --qros-mono: 'JetBrains Mono', 'SFMono-Regular', Menlo, monospace;
        }

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        }

        .stApp {
            background:
                radial-gradient(circle at 14% -8%, rgba(94, 234, 212, 0.13), transparent 32%),
                radial-gradient(circle at 82% 4%, rgba(167, 139, 250, 0.13), transparent 30%),
                linear-gradient(135deg, #05070b 0%, #07111b 48%, #05070b 100%);
            color: var(--qros-ink);
        }

        .stApp::before {
            content: "";
            position: fixed;
            inset: 0;
            pointer-events: none;
            background-image:
                linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px),
                linear-gradient(90deg, rgba(255,255,255,0.02) 1px, transparent 1px);
            background-size: 42px 42px;
            mask-image: linear-gradient(to bottom, rgba(0,0,0,0.55), transparent 70%);
            z-index: 0;
        }

        [data-testid="stSidebar"] {
            background:
                linear-gradient(180deg, rgba(8, 13, 22, 0.96), rgba(5, 8, 14, 0.98)),
                radial-gradient(circle at 20% 0%, rgba(94, 234, 212, 0.12), transparent 36%);
            border-right: 1px solid var(--qros-border);
            box-shadow: 20px 0 60px rgba(0, 0, 0, 0.28);
        }
        [data-testid="stSidebar"] * { color: var(--qros-ink); }
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
        [data-testid="stSidebar"] .stCaptionContainer {
            color: var(--qros-muted);
        }

        .block-container {
            padding-top: 1.35rem;
            padding-bottom: 4rem;
            max-width: 1500px;
            position: relative;
            z-index: 1;
        }

        h1, h2, h3 {
            color: var(--qros-ink);
            letter-spacing: -0.035em;
        }
        h1 { font-size: 2.45rem; font-weight: 800; }
        h2 { font-size: 1.38rem; font-weight: 760; margin-top: 1rem; }
        h3 { font-size: 1rem; font-weight: 720; }

        p, li, label, .stMarkdown { color: var(--qros-ink); }

        div[data-testid="stTextInput"] input,
        div[data-testid="stNumberInput"] input,
        div[data-baseweb="select"] > div,
        textarea {
            background: rgba(8, 13, 22, 0.8) !important;
            border: 1px solid var(--qros-border) !important;
            border-radius: 14px !important;
            color: var(--qros-ink) !important;
            box-shadow: inset 0 1px 0 rgba(255,255,255,0.03);
        }

        .stButton > button,
        [data-testid="baseButton-secondary"],
        [data-testid="baseButton-primary"] {
            border-radius: 999px !important;
            border: 1px solid rgba(125, 211, 252, 0.28) !important;
            background: linear-gradient(135deg, rgba(94,234,212,0.16), rgba(125,211,252,0.10)) !important;
            color: var(--qros-ink) !important;
            font-weight: 700 !important;
            letter-spacing: -0.01em;
            box-shadow: 0 12px 28px rgba(0,0,0,0.24);
            transition: transform .16s ease, border-color .16s ease, background .16s ease;
        }
        .stButton > button:hover,
        [data-testid="baseButton-secondary"]:hover,
        [data-testid="baseButton-primary"]:hover {
            transform: translateY(-1px);
            border-color: rgba(94, 234, 212, 0.58) !important;
            background: linear-gradient(135deg, rgba(94,234,212,0.24), rgba(125,211,252,0.15)) !important;
        }

        div[data-testid="stMetric"] {
            background:
                linear-gradient(180deg, rgba(18, 27, 42, 0.95), rgba(10, 15, 25, 0.95));
            border: 1px solid var(--qros-border);
            border-radius: var(--qros-radius);
            padding: 1rem 1.05rem;
            box-shadow: var(--qros-shadow);
        }
        div[data-testid="stMetricLabel"] p { color: var(--qros-muted); }
        div[data-testid="stMetricValue"] {
            font-family: var(--qros-mono);
            font-size: 1.32rem;
            letter-spacing: -0.04em;
        }

        .qros-hero, .qros-card, .qros-link-card, .qros-news-card, .qros-sidebar-card {
            background:
                linear-gradient(180deg, rgba(18, 27, 42, 0.92), rgba(8, 13, 22, 0.92));
            border: 1px solid var(--qros-border);
            border-radius: var(--qros-radius);
            padding: 1.05rem;
            box-shadow: var(--qros-shadow);
            backdrop-filter: blur(18px);
        }
        .qros-hero {
            position: relative;
            overflow: hidden;
            padding: 1.65rem 1.75rem;
            margin-bottom: 1.1rem;
            min-height: 178px;
            background:
                radial-gradient(circle at 82% 18%, rgba(94,234,212,0.24), transparent 28%),
                radial-gradient(circle at 18% 0%, rgba(167,139,250,0.19), transparent 32%),
                linear-gradient(135deg, rgba(18,27,42,0.98), rgba(5,9,15,0.94));
        }
        .qros-hero::after {
            content: "";
            position: absolute;
            inset: auto 1.2rem 1rem auto;
            width: 260px;
            height: 1px;
            background: linear-gradient(90deg, transparent, rgba(94,234,212,0.75));
            opacity: .7;
        }
        .qros-kicker {
            color: var(--qros-cyan);
            font-family: var(--qros-mono);
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.12em;
            text-transform: uppercase;
        }
        .qros-title {
            max-width: 880px;
            font-size: clamp(2.1rem, 4vw, 4.05rem);
            line-height: .95;
            font-weight: 820;
            letter-spacing: -0.07em;
            margin: 0.42rem 0 0.52rem;
        }
        .qros-subtitle {
            max-width: 760px;
            color: var(--qros-muted);
            font-size: 1.02rem;
            line-height: 1.55;
        }
        .qros-card {
            position: relative;
            min-height: 104px;
            transition: transform .18s ease, border-color .18s ease, background .18s ease;
        }
        .qros-card:hover, .qros-link-card:hover, .qros-news-card:hover {
            transform: translateY(-2px);
            border-color: var(--qros-border-strong);
            background:
                linear-gradient(180deg, rgba(22, 33, 51, 0.95), rgba(9, 15, 25, 0.95));
        }
        .qros-card-title {
            font-family: var(--qros-mono);
            font-size: 0.72rem;
            color: var(--qros-muted);
            margin-bottom: 0.48rem;
            text-transform: uppercase;
            letter-spacing: .08em;
        }
        .qros-card-value {
            font-family: var(--qros-mono);
            font-size: 1.42rem;
            line-height: 1.05;
            font-weight: 760;
            letter-spacing: -0.05em;
        }
        .qros-card-detail {
            color: var(--qros-muted);
            font-size: 0.82rem;
            line-height: 1.45;
            margin-top: 0.45rem;
        }
        .qros-positive { color: var(--qros-green); }
        .qros-negative { color: var(--qros-red); }
        .qros-neutral { color: var(--qros-amber); }
        .qros-badge {
            display: inline-flex;
            align-items: center;
            border: 1px solid var(--qros-border);
            border-radius: 999px;
            padding: 0.32rem 0.68rem;
            margin: 0.22rem 0.3rem 0.22rem 0;
            background: rgba(125, 211, 252, 0.08);
            color: #dffbff;
            font-size: 0.72rem;
            font-family: var(--qros-mono);
            font-weight: 700;
            letter-spacing: -0.02em;
        }
        .qros-section {
            color: var(--qros-ink);
            font-size: 1.08rem;
            font-weight: 780;
            letter-spacing: -0.035em;
            margin: 1.35rem 0 0.18rem;
            padding-top: .15rem;
        }
        .qros-section-subtitle {
            color: var(--qros-muted);
            font-size: 0.88rem;
            line-height: 1.45;
            margin-bottom: 0.68rem;
        }
        .qros-link-card a { color: var(--qros-cyan); text-decoration: none; font-weight: 700; }
        .qros-news-card a { color: var(--qros-text); text-decoration: none; font-weight: 740; }
        .qros-muted { color: var(--qros-muted); }

        .qros-sidebar-brand {
            margin: .3rem 0 1rem;
            padding: 1rem;
            border-radius: 20px;
            border: 1px solid var(--qros-border);
            background:
                radial-gradient(circle at 18% 0%, rgba(94,234,212,0.18), transparent 34%),
                linear-gradient(180deg, rgba(17, 26, 40, .88), rgba(8, 13, 22, .88));
        }
        .qros-sidebar-mark {
            display: inline-grid;
            place-items: center;
            width: 34px;
            height: 34px;
            border-radius: 12px;
            background: linear-gradient(135deg, rgba(94,234,212,.32), rgba(167,139,250,.24));
            border: 1px solid rgba(255,255,255,.12);
            font-weight: 800;
            margin-bottom: .7rem;
        }
        .qros-sidebar-title {
            font-size: 1.18rem;
            font-weight: 790;
            letter-spacing: -0.045em;
        }
        .qros-sidebar-subtitle {
            color: var(--qros-muted);
            font-size: .78rem;
            line-height: 1.35;
            margin-top: .2rem;
        }
        .qros-status-row {
            display: flex;
            gap: .42rem;
            flex-wrap: wrap;
            margin: .85rem 0 .35rem;
        }

        div[role="radiogroup"] label {
            border-radius: 14px;
            padding: .3rem .45rem;
            margin: .08rem 0;
            transition: background .16s ease, transform .16s ease;
        }
        div[role="radiogroup"] label:hover {
            background: rgba(125, 211, 252, 0.08);
            transform: translateX(2px);
        }

        .stDataFrame {
            border: 1px solid var(--qros-border);
            border-radius: var(--qros-radius);
            overflow: hidden;
            box-shadow: var(--qros-shadow);
        }
        [data-testid="stDataFrameResizable"] {
            border-radius: var(--qros-radius);
            overflow: hidden;
        }
        [data-testid="stExpander"] {
            border: 1px solid var(--qros-border);
            border-radius: var(--qros-radius);
            background: rgba(10, 15, 25, 0.58);
        }
        [data-testid="stAlert"] {
            border-radius: 16px;
            border: 1px solid var(--qros-border);
        }
        code {
            color: var(--qros-cyan);
            background: rgba(94, 234, 212, 0.08);
            border: 1px solid rgba(94, 234, 212, 0.12);
            border-radius: 8px;
            padding: .12rem .35rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
