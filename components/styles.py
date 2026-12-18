import streamlit as st


def load_css():
    """Apply the studymateai modern canvas theme, animations, and deploy removal."""
    st.markdown(
        """
        <style>

        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');

        /* ======================================
           DESIGN TOKENS
        ====================================== */
        :root {
            --sm-bg: #F8FAFC;
            --sm-surface: #FFFFFF;
            --sm-surface-soft: rgba(255, 255, 255, 0.86);
            --sm-border: #E2E8F0;
            --sm-border-strong: #CBD5E1;
            --sm-text: #0F172A;
            --sm-text-muted: #475569;
            --sm-text-soft: #64748B;
            --sm-blue: #2563EB;
            --sm-indigo: #4F46E5;
            --sm-cyan: #06B6D4;
            --sm-grad: linear-gradient(135deg, #2563EB 0%, #4F46E5 55%, #06B6D4 100%);
            --sm-grad-btn: linear-gradient(110deg, #2563EB 0%, #4F46E5 50%, #2563EB 100%);
            --sm-shadow-sm: 0 2px 10px rgba(15, 23, 42, 0.04);
            --sm-shadow-md: 0 10px 30px rgba(37, 99, 235, 0.08), 0 2px 8px rgba(15, 23, 42, 0.04);
            --sm-shadow-lg: 0 18px 42px rgba(37, 99, 235, 0.14), 0 4px 12px rgba(15, 23, 42, 0.06);
            --sm-ease: cubic-bezier(0.22, 1, 0.36, 1);
        }

        /* ======================================
           KEYFRAME ANIMATIONS
        ====================================== */
        @keyframes smFadeUp {
            0% {
                opacity: 0;
                transform: translateY(14px);
            }
            100% {
                opacity: 1;
                transform: translateY(0);
            }
        }

        @keyframes smSlideIn {
            0% {
                opacity: 0;
                transform: translateX(-8px) translateY(6px);
            }
            100% {
                opacity: 1;
                transform: translateX(0) translateY(0);
            }
        }

        @keyframes smGradientFlow {
            0% { background-position: 0% 50%; }
            50% { background-position: 100% 50%; }
            100% { background-position: 0% 50%; }
        }

        @keyframes smFloat {
            0%, 100% { transform: translateY(0px) scale(1); }
            50% { transform: translateY(-7px) scale(1.02); }
        }

        @keyframes smPulseDot {
            0% {
                box-shadow: 0 0 0 0 rgba(22, 163, 74, 0.55);
            }
            70% {
                box-shadow: 0 0 0 8px rgba(22, 163, 74, 0);
            }
            100% {
                box-shadow: 0 0 0 0 rgba(22, 163, 74, 0);
            }
        }

        @keyframes smMeshGlow {
            0%, 100% { opacity: 0.92; }
            50% { opacity: 1; }
        }

        /* ======================================
           GLOBAL CANVAS
        ====================================== */
        html,
        body,
        .stApp,
        [data-testid="stAppViewContainer"] {
            font-family: "Plus Jakarta Sans", "Segoe UI", system-ui, -apple-system, sans-serif;
            color: var(--sm-text);
        }

        [data-testid="stAppViewContainer"] {
            background-color: var(--sm-bg);
            background-image:
                radial-gradient(at 8% 4%, rgba(37, 99, 235, 0.09) 0px, transparent 42%),
                radial-gradient(at 94% 6%, rgba(6, 182, 212, 0.09) 0px, transparent 38%),
                radial-gradient(at 82% 88%, rgba(79, 70, 229, 0.07) 0px, transparent 44%),
                radial-gradient(at 15% 92%, rgba(37, 99, 235, 0.05) 0px, transparent 40%);
        }

        code, pre {
            font-family: "JetBrains Mono", Consolas, monospace;
        }

        .block-container {
            padding-top: 2.1rem;
            padding-bottom: 3rem;
            padding-left: 2.6rem;
            padding-right: 2.6rem;
            max-width: 1360px;
            animation: smFadeUp 0.55s var(--sm-ease) both;
        }

        /* ======================================
           HEADINGS & PROSE
        ====================================== */
        h1 {
            font-family: "Plus Jakarta Sans", "Segoe UI", sans-serif;
            font-size: 2.25rem;
            font-weight: 800;
            letter-spacing: -0.03em;
            color: var(--sm-text);
            margin-bottom: 0.35rem;
            animation: smFadeUp 0.45s var(--sm-ease) both;
        }

        h2 {
            font-family: "Plus Jakarta Sans", "Segoe UI", sans-serif;
            font-size: 1.55rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: var(--sm-text);
        }

        h3 {
            font-family: "Plus Jakarta Sans", "Segoe UI", sans-serif;
            font-size: 1.2rem;
            font-weight: 700;
            letter-spacing: -0.015em;
            color: #1E293B;
        }

        p {
            color: var(--sm-text-muted);
            line-height: 1.7;
        }

        hr {
            border: none;
            height: 1px;
            background: linear-gradient(90deg, transparent 0%, #CBD5E1 20%, #CBD5E1 80%, transparent 100%);
            margin: 1.15rem 0;
        }

        /* ======================================
           SIDEBAR / NAVBAR
        ====================================== */
        section[data-testid="stSidebar"] {
            background: #FFFFFF;
            border-right: 1px solid var(--sm-border);
            box-shadow: 2px 0 18px rgba(15, 23, 42, 0.03);
        }

        section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
            padding: 1rem 1rem 0.65rem 1rem;
            border-bottom: 1px solid rgba(226, 232, 240, 0.75);
            margin-bottom: 0.35rem;
        }

        section[data-testid="stSidebar"] [data-testid="stLogo"] {
            height: 2.85rem !important;
            max-width: 100% !important;
            transition: transform 0.35s var(--sm-ease), filter 0.35s var(--sm-ease);
        }

        section[data-testid="stSidebar"] [data-testid="stLogo"]:hover {
            transform: translateY(-1px) scale(1.02);
            filter: drop-shadow(0 4px 10px rgba(37, 99, 235, 0.18));
        }

        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3 {
            color: var(--sm-text);
            font-size: 0.95rem;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #475569;
            margin-bottom: 0.45rem;
        }

        /* Navigation links inside sidebar */
        section[data-testid="stSidebarNav"] a,
        [data-testid="stSidebarNavLink"] {
            border-radius: 10px !important;
            margin: 2px 6px !important;
            padding: 0.48rem 0.75rem !important;
            pointer-events: auto !important;
            cursor: pointer !important;
            transition:
                background-color 0.2s var(--sm-ease),
                transform 0.2s var(--sm-ease),
                box-shadow 0.2s var(--sm-ease) !important;
        }

        [data-testid="stSidebarNavLink"]:hover {
            background: #EFF6FF !important;
            transform: translateX(3px);
        }

        [data-testid="stSidebarNavLink"][aria-current="page"] {
            background: linear-gradient(90deg, rgba(37, 99, 235, 0.13) 0%, rgba(79, 70, 229, 0.07) 100%) !important;
            border-left: 3px solid var(--sm-blue);
            box-shadow: 0 2px 8px rgba(37, 99, 235, 0.08);
        }

        [data-testid="stSidebarNavLink"][aria-current="page"] span {
            color: #1D4ED8 !important;
            font-weight: 700 !important;
        }

        /* ======================================
           BUTTONS (guaranteed crisp white text on solid gradient bars)
        ====================================== */
        .stButton button,
        .stDownloadButton button,
        div[data-testid="stFormSubmitButton"] button,
        .stButton button p,
        .stDownloadButton button p,
        div[data-testid="stFormSubmitButton"] button p,
        .stButton button span,
        .stDownloadButton button span,
        div[data-testid="stFormSubmitButton"] button span,
        .stButton button div,
        .stDownloadButton button div,
        div[data-testid="stFormSubmitButton"] button div,
        .stButton button a,
        .stDownloadButton button a,
        div[data-testid="stFormSubmitButton"] button a {
            color: #FFFFFF !important;
            -webkit-text-fill-color: #FFFFFF !important;
            fill: #FFFFFF !important;
        }

        .stButton button,
        .stDownloadButton button,
        div[data-testid="stFormSubmitButton"] button {
            position: relative;
            overflow: hidden;
            width: 100%;
            min-height: 44px;
            height: auto;
            border-radius: 11px;
            border: 1px solid rgba(37, 99, 235, 0.9);
            background: var(--sm-grad-btn);
            background-size: 200% 200%;
            color: #FFFFFF !important;
            font-weight: 600;
            letter-spacing: -0.005em;
            box-shadow: 0 4px 12px rgba(37, 99, 235, 0.18);
            transition:
                transform 0.24s var(--sm-ease),
                box-shadow 0.24s var(--sm-ease),
                background-position 0.45s var(--sm-ease),
                border-color 0.24s var(--sm-ease);
            cursor: pointer;
        }

        .stButton button::after,
        .stDownloadButton button::after,
        div[data-testid="stFormSubmitButton"] button::after {
            content: "";
            position: absolute;
            top: 0;
            left: -120%;
            width: 60%;
            height: 100%;
            background: linear-gradient(
                120deg,
                transparent 0%,
                rgba(255, 255, 255, 0.22) 50%,
                transparent 100%
            );
            transition: left 0.55s var(--sm-ease);
            pointer-events: none;
        }

        .stButton button:hover,
        .stDownloadButton button:hover,
        div[data-testid="stFormSubmitButton"] button:hover,
        .stButton button:focus,
        .stDownloadButton button:focus,
        div[data-testid="stFormSubmitButton"] button:focus {
            background-position: 100% 50%;
            border-color: #1D4ED8;
            transform: translateY(-1px);
            box-shadow: 0 8px 20px rgba(37, 99, 235, 0.26);
        }

        .stButton button:hover::after,
        .stDownloadButton button:hover::after,
        div[data-testid="stFormSubmitButton"] button:hover::after {
            left: 140%;
        }

        .stButton button:active,
        .stDownloadButton button:active,
        div[data-testid="stFormSubmitButton"] button:active {
            transform: translateY(0) scale(0.985);
            box-shadow: 0 3px 10px rgba(37, 99, 235, 0.22);
        }

        .stButton button:disabled,
        .stDownloadButton button:disabled,
        div[data-testid="stFormSubmitButton"] button:disabled {
            background: #93C5FD;
            border-color: #93C5FD;
            opacity: 0.78;
            cursor: not-allowed;
            transform: none;
            box-shadow: none;
        }

        .stButton button:disabled::after,
        .stDownloadButton button:disabled::after {
            display: none;
        }

        .stButton button:disabled p,
        .stDownloadButton button:disabled p,
        div[data-testid="stFormSubmitButton"] button:disabled p {
            color: #FFFFFF !important;
            -webkit-text-fill-color: #FFFFFF !important;
        }

        /* Page links styled as crisp interactive navigation pills */
        [data-testid="stPageLink-NavLink"] {
            border-radius: 11px !important;
            border: 1px solid var(--sm-border) !important;
            background: var(--sm-surface) !important;
            padding: 0.55rem 0.9rem !important;
            pointer-events: auto !important;
            cursor: pointer !important;
            box-shadow: var(--sm-shadow-sm);
            transition:
                transform 0.2s var(--sm-ease),
                border-color 0.2s var(--sm-ease),
                box-shadow 0.2s var(--sm-ease),
                background-color 0.2s var(--sm-ease) !important;
        }

        [data-testid="stPageLink-NavLink"]:hover {
            transform: translateY(-2px);
            border-color: #93C5FD !important;
            background: #EFF6FF !important;
            box-shadow: var(--sm-shadow-md);
        }

        /* Selected blue tabs */
        .stTabs [role="tab"] {
            border-radius: 10px;
            padding: 9px 18px;
            font-weight: 600;
            transition: all 0.22s var(--sm-ease);
        }

        .stTabs [role="tab"][aria-selected="true"],
        .stTabs [role="tab"][aria-selected="true"] p,
        .stTabs [role="tab"][aria-selected="true"] span,
        .stTabs [role="tab"][aria-selected="true"] div {
            background: var(--sm-grad);
            color: #FFFFFF !important;
            -webkit-text-fill-color: #FFFFFF !important;
            box-shadow: 0 4px 12px rgba(37, 99, 235, 0.22);
        }

        /* ======================================
           CONTAINERS, CARDS & METRICS
        ====================================== */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background: #FFFFFF;
            border: 1px solid #E2E8F0 !important;
            border-radius: 16px !important;
            box-shadow: var(--sm-shadow-sm);
            transition:
                transform 0.22s var(--sm-ease),
                box-shadow 0.22s var(--sm-ease),
                border-color 0.22s var(--sm-ease);
        }

        div[data-testid="stVerticalBlockBorderWrapper"]:hover {
            border-color: rgba(147, 197, 253, 0.9) !important;
            box-shadow: var(--sm-shadow-md);
        }

        div[data-testid="stMetric"],
        div[data-testid="metric-container"] {
            border: 1px solid var(--sm-border);
            border-radius: 14px;
            padding: 14px 16px;
            background: #FFFFFF;
            box-shadow: var(--sm-shadow-sm);
            transition:
                transform 0.22s var(--sm-ease),
                box-shadow 0.22s var(--sm-ease),
                border-color 0.22s var(--sm-ease);
        }

        div[data-testid="stMetric"]:hover,
        div[data-testid="metric-container"]:hover {
            transform: translateY(-3px);
            border-color: #BFDBFE;
            box-shadow: var(--sm-shadow-md);
        }

        /* ======================================
           INPUTS & FILE UPLOADER
        ====================================== */
        .stTextInput input,
        .stTextArea textarea,
        .stNumberInput input {
            border-radius: 11px !important;
            border: 1px solid var(--sm-border-strong) !important;
            background: #FFFFFF !important;
            transition: border-color 0.2s var(--sm-ease), box-shadow 0.2s var(--sm-ease) !important;
        }

        .stTextInput input:focus,
        .stTextArea textarea:focus,
        .stNumberInput input:focus {
            border-color: var(--sm-blue) !important;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.14) !important;
        }

        div[data-testid="stFileUploader"] {
            border: 2px dashed #93C5FD;
            border-radius: 16px;
            background: linear-gradient(135deg, #EFF6FF 0%, #FFFFFF 100%);
            padding: 20px;
            pointer-events: auto !important;
            transition: border-color 0.22s var(--sm-ease), box-shadow 0.22s var(--sm-ease);
        }

        div[data-testid="stFileUploader"]:hover {
            border-color: var(--sm-blue);
            box-shadow: var(--sm-shadow-md);
        }

        div[data-testid="stFileUploaderDropzone"],
        div[data-testid="stFileUploaderDropzone"] button {
            pointer-events: auto !important;
            cursor: pointer !important;
        }

        /* ======================================
           PROGRESS BAR, ALERTS & CHAT
        ====================================== */
        div[data-testid="stProgress"] > div > div > div > div {
            background: linear-gradient(90deg, #2563EB 0%, #4F46E5 50%, #06B6D4 100%);
            background-size: 200% 100%;
            animation: smGradientFlow 3.5s ease infinite;
            border-radius: 999px;
        }

        div[data-testid="stAlert"] {
            border-radius: 13px !important;
            box-shadow: var(--sm-shadow-sm);
            animation: smFadeUp 0.4s var(--sm-ease) both;
        }

        div[data-testid="stChatMessage"] {
            border-radius: 16px;
            padding: 18px 22px;
            border: 1px solid var(--sm-border);
            background: #FFFFFF;
            margin-bottom: 14px;
            box-shadow: var(--sm-shadow-sm);
            animation: smSlideIn 0.34s var(--sm-ease) both;
            transition: border-color 0.22s var(--sm-ease), box-shadow 0.22s var(--sm-ease);
        }

        div[data-testid="stChatMessage"] p {
            color: #1E293B;
            line-height: 1.72;
            font-size: 0.975rem;
            margin-bottom: 0.65rem;
        }

        div[data-testid="stChatMessage"] h2,
        div[data-testid="stChatMessage"] h3 {
            color: #0F172A;
            margin-top: 1.05rem;
            margin-bottom: 0.45rem;
            letter-spacing: -0.015em;
        }

        div[data-testid="stChatMessage"] ul,
        div[data-testid="stChatMessage"] ol {
            padding-left: 1.25rem;
            margin-top: 0.25rem;
            margin-bottom: 0.75rem;
        }

        div[data-testid="stChatMessage"] li {
            color: #1E293B;
            line-height: 1.68;
            margin-bottom: 0.32rem;
        }

        div[data-testid="stChatMessage"] blockquote {
            border-left: 3px solid #2563EB;
            background: #F8FAFC;
            padding: 8px 14px;
            border-radius: 0 8px 8px 0;
            color: #334155;
            margin: 0.65rem 0;
        }

        div[data-testid="stChatMessage"]:hover {
            border-color: #CBD5E1;
            box-shadow: var(--sm-shadow-md);
        }

        div[data-testid="stChatInput"] {
            border-radius: 14px !important;
            box-shadow: 0 6px 24px rgba(15, 23, 42, 0.06);
        }

        div[data-testid="stExpander"] {
            border-radius: 13px !important;
            border: 1px solid var(--sm-border) !important;
            background: rgba(255, 255, 255, 0.92);
            overflow: hidden;
            transition: border-color 0.22s var(--sm-ease), box-shadow 0.22s var(--sm-ease);
        }

        div[data-testid="stExpander"]:hover {
            border-color: #BFDBFE !important;
        }

        /* Tables */
        table {
            width: 100%;
            border-collapse: collapse;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: var(--sm-shadow-sm);
            margin: 0.75rem 0;
        }

        thead {
            background: linear-gradient(90deg, #EFF6FF 0%, #F1F5F9 100%);
        }

        th {
            color: #0F172A;
            font-weight: 700;
            text-align: left;
            border-bottom: 2px solid #CBD5E1;
        }

        td {
            border-bottom: 1px solid #E2E8F0;
            color: #334155;
        }

        th, td {
            padding: 11px 14px;
        }

        tbody tr:hover {
            background: #F8FAFC;
        }

        /* ======================================
           HOME HERO & FEATURE CARDS
        ====================================== */
        .sm-hero {
            position: relative;
            overflow: hidden;
            background: linear-gradient(135deg, #0F172A 0%, #1E293B 45%, #1E3A8A 100%);
            border-radius: 22px;
            padding: 36px 40px;
            margin-bottom: 22px;
            color: #FFFFFF;
            box-shadow: 0 22px 50px rgba(30, 58, 138, 0.24);
            animation: smFadeUp 0.55s var(--sm-ease) both;
        }

        .sm-hero::before {
            content: "";
            position: absolute;
            top: -40%;
            right: -8%;
            width: 340px;
            height: 340px;
            border-radius: 50%;
            background: radial-gradient(circle, rgba(6, 182, 212, 0.36) 0%, rgba(79, 70, 229, 0.14) 55%, transparent 72%);
            animation: smFloat 7s ease-in-out infinite;
            pointer-events: none;
        }

        .sm-hero::after {
            content: "";
            position: absolute;
            bottom: 0;
            left: 0;
            right: 0;
            height: 4px;
            background: linear-gradient(90deg, #2563EB, #4F46E5, #06B6D4, #2563EB);
            background-size: 200% 100%;
            animation: smGradientFlow 5s linear infinite;
        }

        .sm-hero-eyebrow {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: rgba(255, 255, 255, 0.12);
            border: 1px solid rgba(255, 255, 255, 0.22);
            backdrop-filter: blur(8px);
            color: #E0F2FE;
            padding: 5px 14px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            margin-bottom: 14px;
        }

        .sm-hero-title {
            font-size: 2.35rem;
            font-weight: 800;
            line-height: 1.15;
            letter-spacing: -0.03em;
            color: #FFFFFF;
            margin: 0 0 12px 0;
            max-width: 720px;
        }

        .sm-hero-title span {
            background: linear-gradient(90deg, #60A5FA 0%, #38BDF8 50%, #A5B4FC 100%);
            -webkit-background-clip: text;
            background-clip: text;
            color: transparent;
        }

        .sm-hero-sub {
            font-size: 1.02rem;
            line-height: 1.65;
            color: rgba(226, 232, 240, 0.92);
            max-width: 680px;
            margin: 0;
        }

        .sm-feature-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 14px;
            margin: 12px 0 22px 0;
        }

        .sm-feature-card {
            background: #FFFFFF;
            border: 1px solid var(--sm-border);
            border-radius: 16px;
            padding: 18px 20px;
            box-shadow: var(--sm-shadow-sm);
            transition:
                transform 0.22s var(--sm-ease),
                box-shadow 0.22s var(--sm-ease),
                border-color 0.22s var(--sm-ease);
        }

        .sm-feature-card:hover {
            transform: translateY(-3px);
            border-color: #93C5FD;
            box-shadow: var(--sm-shadow-md);
        }

        .sm-feature-card-title {
            font-size: 1rem;
            font-weight: 700;
            color: #0F172A;
            margin: 8px 0 4px 0;
        }

        .sm-feature-card-text {
            font-size: 0.88rem;
            line-height: 1.55;
            color: #475569;
            margin: 0;
        }

        .sm-feature-icon {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 44px;
            height: 44px;
            border-radius: 12px;
            font-size: 1.35rem;
            margin-bottom: 10px;
            background: linear-gradient(135deg, #EFF6FF 0%, #E0E7FF 100%);
            border: 1px solid #BFDBFE;
            transition: transform 0.24s var(--sm-ease);
        }

        div[data-testid="stVerticalBlockBorderWrapper"]:hover .sm-feature-icon {
            transform: scale(1.08) rotate(-3deg);
        }

        .sm-pulse-dot {
            display: inline-block;
            width: 9px;
            height: 9px;
            border-radius: 50%;
            background: #22C55E;
            margin-right: 7px;
            vertical-align: middle;
            animation: smPulseDot 2.1s infinite;
        }

        .sm-animate-in {
            animation: smFadeUp 0.5s var(--sm-ease) both;
        }

        /* ======================================
           BADGES, QUIZ & ASK AI HELPERS
        ====================================== */
        .sm-badge {
            display: inline-block;
            padding: 3px 11px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.01em;
            margin-right: 6px;
            margin-bottom: 4px;
            transition: transform 0.18s var(--sm-ease);
        }

        .sm-badge:hover {
            transform: translateY(-1px);
        }

        .sm-badge-blue {
            background: #EFF6FF;
            color: #1D4ED8;
            border: 1px solid #BFDBFE;
        }

        .sm-badge-indigo {
            background: #EEF2FF;
            color: #4338CA;
            border: 1px solid #C7D2FE;
        }

        .sm-badge-green {
            background: #F0FDF4;
            color: #15803D;
            border: 1px solid #BBF7D0;
        }

        .sm-badge-red {
            background: #FEF2F2;
            color: #B91C1C;
            border: 1px solid #FECACA;
        }

        .sm-badge-amber {
            background: #FFFBEB;
            color: #B45309;
            border: 1px solid #FDE68A;
        }

        .sm-badge-gray {
            background: #F1F5F9;
            color: #334155;
            border: 1px solid #E2E8F0;
        }

        .sm-context-bar {
            background: #FFFFFF;
            border: 1px solid var(--sm-border);
            border-radius: 14px;
            padding: 11px 16px;
            margin-bottom: 16px;
            font-size: 0.88rem;
            color: #334155;
            box-shadow: var(--sm-shadow-sm);
        }

        .sm-source-quote {
            border-left: 3px solid var(--sm-blue);
            background: #F8FAFC;
            padding: 11px 15px;
            border-radius: 0 10px 10px 0;
            font-size: 0.9rem;
            color: #334155;
            margin: 6px 0 12px 0;
            line-height: 1.6;
        }

        .sm-meta-line {
            font-size: 0.8rem;
            color: var(--sm-text-soft);
            margin-top: 8px;
            padding-top: 7px;
            border-top: 1px dashed #E2E8F0;
        }

        .sm-quiz-banner {
            background: linear-gradient(135deg, #EFF6FF 0%, #F5F3FF 60%, #ECFEFF 100%);
            border: 1px solid #BFDBFE;
            border-radius: 15px;
            padding: 18px 22px;
            margin-bottom: 18px;
            box-shadow: var(--sm-shadow-sm);
        }

        .sm-quiz-pass {
            background: linear-gradient(135deg, #F0FDF4 0%, #ECFDF5 100%);
            border: 1px solid #86EFAC;
            border-radius: 13px;
            padding: 14px 18px;
            color: #166534;
            font-weight: 600;
            margin-bottom: 14px;
            box-shadow: var(--sm-shadow-sm);
        }

        .sm-quiz-fail {
            background: linear-gradient(135deg, #FEF2F2 0%, #FFF1F2 100%);
            border: 1px solid #FCA5A5;
            border-radius: 13px;
            padding: 14px 18px;
            color: #991B1B;
            font-weight: 600;
            margin-bottom: 14px;
            box-shadow: var(--sm-shadow-sm);
        }

        /* ======================================
           LOADING ANIMATIONS (Crisp Circular Spinner)
        ====================================== */
        @keyframes smSpin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }

        .sm-typing-loader {
            display: inline-flex;
            align-items: center;
            gap: 12px;
            padding: 10px 18px;
            border-radius: 999px;
            background: #FFFFFF;
            border: 1px solid #BFDBFE;
            box-shadow: 0 4px 14px rgba(37, 99, 235, 0.09);
            color: #1E3A8A;
            font-size: 0.9rem;
            font-weight: 600;
            line-height: 1.2;
            margin: 4px 0 8px 0;
        }

        .sm-circle-spinner {
            width: 20px;
            height: 20px;
            min-width: 20px;
            min-height: 20px;
            border-radius: 50%;
            border: 2.5px solid #DBEAFE;
            border-top-color: #2563EB;
            border-right-color: #4F46E5;
            box-sizing: border-box;
            flex: 0 0 20px;
            animation: smSpin 0.78s linear infinite;
        }

        div[data-testid="stSpinner"] {
            display: inline-flex !important;
            align-items: center !important;
            width: fit-content !important;
            max-width: 100% !important;
            padding: 10px 18px !important;
            border-radius: 999px !important;
            background: #FFFFFF !important;
            border: 1px solid #BFDBFE !important;
            box-shadow: 0 4px 14px rgba(37, 99, 235, 0.09) !important;
            margin: 6px 0 !important;
        }

        div[data-testid="stSpinner"] > div {
            display: flex !important;
            align-items: center !important;
            gap: 12px !important;
            width: auto !important;
        }

        div[data-testid="stSpinner"] > div > i,
        div[data-testid="stSpinner"] > div > div:first-child {
            width: 20px !important;
            height: 20px !important;
            min-width: 20px !important;
            min-height: 20px !important;
            border-radius: 50% !important;
            border: 2.5px solid #DBEAFE !important;
            border-top-color: #2563EB !important;
            border-right-color: #4F46E5 !important;
            box-sizing: border-box !important;
            flex: 0 0 20px !important;
            padding: 0 !important;
            margin: 0 !important;
            animation: smSpin 0.78s linear infinite !important;
        }

        div[data-testid="stSpinner"] p {
            margin: 0 !important;
            padding: 0 !important;
            color: #1E3A8A !important;
            font-size: 0.9rem !important;
            font-weight: 600 !important;
            line-height: 1.25 !important;
        }

        /* ======================================
           SCROLLBAR
        ====================================== */
        ::-webkit-scrollbar {
            width: 8px;
            height: 8px;
        }

        ::-webkit-scrollbar-track {
            background: #F1F5F9;
        }

        ::-webkit-scrollbar-thumb {
            background: #CBD5E1;
            border-radius: 999px;
        }

        ::-webkit-scrollbar-thumb:hover {
            background: #94A3B8;
        }

        /* ======================================
           STREAMLIT TOOLBAR / DEPLOY
           The app has no deploy flow: hide the Deploy button, menu and
           developer toolbar completely while keeping the sidebar toggle usable.
        ====================================== */
        .stAppDeployButton,
        [data-testid="stAppDeployButton"],
        .stDeployButton,
        [data-testid="stDeployButton"],
        div[class*="DeployButton"],
        [data-testid="stToolbarActions"],
        [data-testid="stToolbar"],
        [data-testid="stAppToolbar"],
        [data-testid="stHeaderActionElements"],
        [data-testid="stMainMenu"],
        [data-testid="stMainMenuPopover"],
        [data-testid="stMainMenuList"],
        [data-testid="stDecoration"],
        #MainMenu,
        footer {
            display: none !important;
            visibility: hidden !important;
        }

        header[data-testid="stHeader"],
        header[data-testid="stAppHeader"] {
            background: transparent !important;
            pointer-events: none !important;
        }

        header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"],
        header[data-testid="stHeader"] [data-testid="collapsedControl"],
        header[data-testid="stAppHeader"] [data-testid="stExpandSidebarButton"],
        header[data-testid="stAppHeader"] [data-testid="collapsedControl"] {
            pointer-events: auto !important;
            visibility: visible !important;
        }

        /* ======================================
           REDUCED MOTION & RESPONSIVE
        ====================================== */
        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
                animation-duration: 0.01ms !important;
                animation-iteration-count: 1 !important;
                transition-duration: 0.01ms !important;
            }
        }

        @media (max-width: 960px) {
            .sm-feature-grid {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }

        @media (max-width: 768px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }
            .sm-hero {
                padding: 24px 22px;
            }
            .sm-hero-title {
                font-size: 1.65rem;
            }
            .sm-feature-grid {
                grid-template-columns: 1fr;
            }
        }

        </style>
        """,
        unsafe_allow_html=True,
    )
