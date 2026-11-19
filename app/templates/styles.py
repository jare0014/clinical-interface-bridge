"""AthenaPractice UI Styling & CSS.

CSS variable tokens, layout grid styles, navigation ribbons,
demographic cards, badges, and modal dialog definitions.
"""

CSS = """
:root {
  --athena-blue: #0876bb;
  --athena-blue-dark: #065b90;
  --athena-blue-light: #d9edf9;
  --athena-blue-hover: #c6e4f4;
  --athena-navy: #142536;
  --athena-tab-dark: #244f80;
  --athena-tab-active: #078dca;
  --bg-workspace: #f4f8fc;
  --border-light: #c9d8e5;
  --text-primary: #1f2d3d;
  --text-muted: #60758a;
  --color-critical: #d32f2f;
  --color-critical-bg: #ffebee;
  --color-warn: #f57c00;
  --color-warn-bg: #fff3e0;
  --color-success: #2e7d32;
  --color-success-bg: #e8f5e9;
}

* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; background: var(--bg-workspace); color: var(--text-primary); font-size: 13px; }
a { color: inherit; text-decoration: none; }

.app-container { display: grid; grid-template-columns: 240px minmax(0, 1fr); min-height: 100vh; }

/* Left Sidebar */
.athena-sidebar { background: var(--athena-blue-light); border-right: 1px solid #7eaac7; display: flex; flex-direction: column; position: relative; }
.sidebar-header { height: 38px; background: var(--athena-blue); color: #fff; padding: 8px 12px; font-size: 15px; font-weight: 700; display: flex; justify-content: space-between; align-items: center; letter-spacing: 0.3px; }
.sidebar-header .collapse-icon { cursor: pointer; opacity: 0.8; font-size: 18px; }

.sidebar-box { margin: 6px 8px; border: 1px solid var(--athena-blue); border-radius: 4px; padding: 8px; text-align: center; background: #e7f4fb; }
.sidebar-box strong { display: block; font-size: 12px; color: var(--athena-navy); }
.sidebar-box .btn-small { margin-top: 6px; width: 100%; background: #328cbd; color: #fff; border: 0; border-radius: 3px; padding: 5px 8px; font-weight: 700; font-size: 11px; cursor: pointer; transition: background 0.15s; }
.sidebar-box .btn-small:hover { background: var(--athena-blue-dark); }

.chart-tree { padding: 4px 6px; flex-grow: 1; overflow-y: auto; }
.chart-tree a { display: block; padding: 6px 10px; color: var(--athena-navy); font-weight: 600; font-size: 12px; border-radius: 3px; margin-bottom: 1px; }
.chart-tree a:hover, .chart-tree a.active { color: var(--athena-blue); background: var(--athena-blue-hover); }
.chart-tree a.section-head { background: #b9dcf0; color: #054e7d; font-weight: 700; margin-top: 4px; }
.chart-tree .sub-link { font-weight: 400; padding-left: 20px; font-size: 11.5px; }

.sidebar-app-tabs { background: var(--athena-tab-dark); border-top: 1px solid #6d91b2; margin-top: auto; }
.sidebar-app-tabs a { display: block; padding: 8px 12px; color: #fff; border-top: 1px solid #3d6896; font-size: 11.5px; font-weight: 500; }
.sidebar-app-tabs a:first-child { border-top: 0; }
.sidebar-app-tabs a:hover { background: #2e6799; }
.sidebar-app-tabs a.active { background: var(--athena-tab-active); font-weight: 700; }

/* Main Workspace */
.workspace-wrapper { display: flex; flex-direction: column; min-height: 100vh; overflow-x: hidden; }

/* Command Ribbon */
.command-ribbon { background: #fff; border-bottom: 1px solid var(--border-light); box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
.ribbon-tabs-bar { display: flex; gap: 14px; padding: 4px 14px 0; background: #ebf3f8; border-bottom: 1px solid var(--border-light); font-size: 12px; }
.ribbon-tabs-bar a, .ribbon-tabs-bar span { color: var(--text-muted); padding: 5px 8px; cursor: pointer; border-bottom: 3px solid transparent; transition: color 0.15s, border-color 0.15s; }
.ribbon-tabs-bar a:hover { color: var(--athena-navy); }
.ribbon-tabs-bar a.active, .ribbon-tabs-bar strong { color: var(--athena-blue); border-bottom: 3px solid var(--athena-blue); padding: 5px 8px; font-weight: 700; cursor: pointer; }

.ribbon-action-bar { display: flex; gap: 10px; padding: 8px 14px; background: #fafcfe; overflow-x: auto; align-items: center; }
.ribbon-btn { background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 4px 8px; text-align: center; cursor: pointer; min-width: 65px; color: var(--athena-navy); font-size: 11px; transition: all 0.15s; }
.ribbon-btn b { display: block; font-size: 18px; color: var(--athena-blue); margin-bottom: 2px; }
.ribbon-btn:hover { background: #e3f1fa; border-color: #b5d7ee; }
.ribbon-btn.primary { background: #e3f2fd; border-color: #90caf9; font-weight: 600; }
.ribbon-btn.primary b { color: #1976d2; }
.ribbon-btn.alert { background: #ffebee; border-color: #ffcdd2; font-weight: 600; }
.ribbon-btn.alert b { color: var(--color-critical); }

.ribbon-spacer { height: 28px; width: 1px; background: var(--border-light); margin: 0 4px; }

/* Patient Search Dropdown in Ribbon */
.patient-quick-select { display: flex; align-items: center; gap: 6px; margin-left: auto; }
.patient-quick-select select { padding: 5px 8px; border: 1px solid var(--border-light); border-radius: 4px; background: #fff; font-size: 12px; font-weight: 600; color: var(--athena-navy); }

/* Content Area */
.workspace-content { padding: 14px 18px; flex-grow: 1; }

/* Patient Demographic Banner */
.patient-banner { background: #fff; border: 1px solid var(--border-light); border-top: 4px solid var(--athena-blue); padding: 12px 16px; margin-bottom: 14px; box-shadow: 0 1px 3px rgba(0,0,0,0.04); }
.banner-top { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1px solid #eef3f7; padding-bottom: 6px; margin-bottom: 10px; }
.banner-name { font-size: 19px; font-weight: 700; color: var(--athena-navy); }
.banner-mrn-badge { background: #e1f0fa; color: var(--athena-blue); padding: 3px 8px; border-radius: 12px; font-size: 11.5px; font-weight: 700; margin-left: 10px; }
.banner-provenance { font-size: 11.5px; color: var(--text-muted); }

.banner-grid { display: grid; grid-template-columns: repeat(6, minmax(110px, 1fr)); gap: 10px 14px; font-size: 12px; }
.banner-cell label { display: block; font-size: 10.5px; text-transform: uppercase; color: var(--text-muted); font-weight: 600; letter-spacing: 0.3px; margin-bottom: 2px; }
.banner-cell span { font-weight: 600; color: var(--athena-navy); }

/* Navigation Sub-Tabs */
.patient-subtabs { display: flex; gap: 2px; border-bottom: 3px solid var(--athena-blue); margin-bottom: 14px; }
.patient-subtabs a { padding: 8px 16px; background: #e3eff7; border: 1px solid #bfd7e7; border-bottom: 0; color: var(--athena-navy); font-weight: 600; font-size: 12px; border-radius: 4px 4px 0 0; }
.patient-subtabs a.active { background: var(--athena-blue); color: #fff; border-color: var(--athena-blue); }
.patient-subtabs a:hover:not(.active) { background: #d3e7f4; }

/* Cards & Panels */
.card-panel { background: #fff; border: 1px solid var(--border-light); border-radius: 4px; padding: 16px; margin-bottom: 14px; box-shadow: 0 1px 2px rgba(0,0,0,0.03); }
.card-panel:target, .patient-banner:target { box-shadow: 0 0 0 2px var(--athena-blue); transition: box-shadow 0.2s ease; }
.card-title-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.card-title { font-size: 14px; font-weight: 700; color: var(--athena-navy); margin: 0; }

/* Clinical Tables */
.clinical-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.clinical-table th { background: #f0f5f9; color: #1c364f; font-weight: 700; text-align: left; padding: 8px 10px; border-bottom: 2px solid #b5ccdf; font-size: 11.5px; white-space: nowrap; }
.clinical-table td { padding: 8px 10px; border-bottom: 1px solid #e1e9f0; vertical-align: middle; }
.clinical-table tr:hover { background: #f7fbfe; }
.clinical-table tr.highlight-panic { background: #fff8f8; }

/* Badges */
.badge { display: inline-block; padding: 2px 7px; border-radius: 10px; font-size: 11px; font-weight: 700; text-align: center; }
.badge-panic { background: var(--color-critical-bg); color: var(--color-critical); border: 1px solid #ffcdd2; animation: pulse 2s infinite; }
.badge-warn { background: var(--color-warn-bg); color: var(--color-warn); border: 1px solid #ffe0b2; }
.badge-normal { background: var(--color-success-bg); color: var(--color-success); border: 1px solid #c8e6c9; }
.badge-mllp { background: #e1f5fe; color: #0288d1; border: 1px solid #b3e5fc; font-family: monospace; }
.badge-ack { background: #e8f5e9; color: #2e7d32; border: 1px solid #a5d6a7; font-weight: 800; font-family: monospace; }

@keyframes pulse {
  0% { box-shadow: 0 0 0 0 rgba(211, 47, 47, 0.4); }
  70% { box-shadow: 0 0 0 4px rgba(211, 47, 47, 0); }
  100% { box-shadow: 0 0 0 0 rgba(211, 47, 47, 0); }
}

/* Modals */
.modal-overlay { display: none; position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.5); z-index: 1000; align-items: center; justify-content: center; }
.modal-overlay.active { display: flex; }
.modal-content { background: #fff; width: 650px; max-width: 95%; max-height: 90vh; border-radius: 6px; box-shadow: 0 8px 24px rgba(0,0,0,0.2); display: flex; flex-direction: column; overflow: hidden; }
.modal-header { background: var(--athena-blue); color: #fff; padding: 12px 16px; font-weight: 700; font-size: 14px; display: flex; justify-content: space-between; align-items: center; }
.modal-header .close-btn { background: transparent; border: 0; color: #fff; font-size: 18px; cursor: pointer; }
.modal-body { padding: 16px; overflow-y: auto; font-size: 12.5px; }
.modal-footer { padding: 10px 16px; background: #f5f8fa; border-top: 1px solid var(--border-light); display: flex; justify-content: flex-end; gap: 10px; }

/* Forms */
.form-group { margin-bottom: 12px; }
.form-group label { display: block; font-weight: 600; margin-bottom: 4px; font-size: 11.5px; color: var(--athena-navy); }
.form-group input, .form-group select, .form-group textarea { width: 100%; padding: 7px 10px; border: 1px solid var(--border-light); border-radius: 4px; font-size: 12px; }

/* Buttons */
.btn { padding: 6px 14px; border-radius: 4px; border: 1px solid transparent; font-weight: 600; font-size: 12px; cursor: pointer; }
.btn-primary { background: var(--athena-blue); color: #fff; }
.btn-primary:hover { background: var(--athena-blue-dark); }
.btn-secondary { background: #fff; border-color: var(--border-light); color: var(--athena-navy); }
.btn-secondary:hover { background: #f0f4f7; }

/* Raw Code Blocks */
pre.wire-box { background: #1e1e1e; color: #dcdcdc; padding: 12px; border-radius: 4px; font-family: Consolas, monospace; font-size: 11.5px; overflow-x: auto; white-space: pre-wrap; line-height: 1.4; border: 1px solid #333; }
"""
