import React, { useState, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMedicine } from '../context/MedicineContext';
import { searchMedicines, checkMedicines } from '../lib/api';
import { Disclaimer } from '../components/Disclaimer';
import {
  ShieldCrossIcon,
  ShieldIcon,
  MedicalCrossIcon,
  DocumentIcon,
  PillIcon,
  ClockIcon,
  BookIcon,
  BalanceIcon,
} from './landing-icons';
import './landing.css';

const BRIEF_LEDGER_ITEMS = [
  {
    num: '01',
    title: 'OpenFDA label monographs',
    desc: 'Boxed warnings and label sections.',
    Icon: BookIcon,
  },
  {
    num: '02',
    title: 'Curated interaction rules',
    desc: 'Pair rules with mechanism and guidance.',
    Icon: BalanceIcon,
  },
  {
    num: '03',
    title: 'Brand alias resolution',
    desc: 'Crocin, Dolo, Ecosprin mapped to generics.',
    Icon: PillIcon,
  },
  {
    num: '04',
    title: 'Severity and stomach score',
    desc: 'Ranked conflicts and stomach stress score.',
    Icon: ShieldCrossIcon,
  },
  {
    num: '05',
    title: '24-hour administration schedule',
    desc: 'Food and timing from wake time.',
    Icon: ClockIcon,
  },
];

const WORKED_CASE_ROWS = [
  {
    pair: 'Warfarin + Aspirin',
    drugs: ['Warfarin', 'Aspirin'],
    severityLabel: 'Critical',
    severityClass: 'sev-crit',
    mechanism:
      'Warfarin makes blood clot more slowly. Aspirin stops platelets from sticking together. Together, bleeding gets much harder to stop, especially in the stomach.',
  },
  {
    pair: 'Warfarin + Ibuprofen',
    drugs: ['Warfarin', 'Ibuprofen'],
    severityLabel: 'Critical',
    severityClass: 'sev-crit',
    mechanism:
      'Ibuprofen makes warfarin stronger, irritates the stomach lining, and affects platelets too. The risk of serious bleeding rises roughly 3 to 5 times.',
  },
  {
    pair: 'Aspirin + Ibuprofen',
    drugs: ['Aspirin', 'Ibuprofen'],
    severityLabel: 'Caution',
    severityClass: 'sev-caut',
    mechanism:
      'Ibuprofen can block the protective effect aspirin has on the heart, and the two together irritate the stomach more than either one alone.',
  },
];

const CHECKER_CAPABILITIES = [
  {
    id: 'labels',
    num: '01',
    name: 'Labels',
    Icon: DocumentIcon,
    desc: 'Maps brands to generics and pulls OpenFDA labels.',
    docketTitle: 'Ingredients and labels',
    rows: [
      { field: 'Input parsing', value: 'Splits comma, semicolon, line entries' },
      { field: 'Brands', value: 'Crocin: Paracetamol; Ecosprin: Aspirin' },
      { field: 'Combinations', value: 'Flags fixed-dose combinations' },
      { field: 'Sources', value: 'Clinical index and OpenFDA cache' },
    ],
    footerNote: 'Medicines we cannot verify are flagged, and the result says so.',
  },
  {
    id: 'interactions',
    num: '02',
    name: 'Interactions',
    Icon: BalanceIcon,
    desc: 'Checks every medicine pair and cites the evidence.',
    docketTitle: 'Pairwise checks',
    rows: [
      { field: 'Warfarin + Aspirin', value: 'Critical: dual bleeding hazard' },
      { field: 'Warfarin + Ibuprofen', value: 'Critical: changes how warfarin is processed, pushes it off blood proteins, and injures the stomach.' },
      { field: 'Aspirin + Ibuprofen', value: 'Caution: COX-1 block, irritation' },
      { field: 'Duplicates', value: 'Detects shared active ingredients' },
    ],
  },
  {
    id: 'severity',
    num: '03',
    name: 'Severity',
    Icon: MedicalCrossIcon,
    desc: 'Ranks findings Critical, Caution, or Safe.',
    docketTitle: 'Severity ranking',
    rows: [
      { field: 'Critical tier', value: 'Hemorrhage, lactic acidosis, rhabdomyolysis, hyperkalemia' },
      { field: 'Caution tier', value: 'Lower efficacy, absorption block, organ strain' },
      { field: 'Compounding', value: 'Bleeding, sedation, hypotension, GI burden' },
      { field: 'Guidance', value: 'Monitoring or substitution notes' },
    ],
    footerNote: 'Safety stays false if coverage is incomplete.',
  },
  {
    id: 'stomach',
    num: '04',
    name: 'Stomach',
    Icon: ShieldIcon,
    desc: 'Scores stomach stress from 0 to 100.',
    docketTitle: 'Stomach score math',
    rows: [
      { field: 'Base profiles', value: 'Warfarin 50, Aspirin 75, Ibuprofen 85' },
      { field: 'Dual NSAIDs', value: '+25 for two NSAIDs' },
      { field: 'Bleed synergy', value: '+30 for anticoagulant plus NSAID' },
      { field: 'PPI credit', value: '-20 for PPI (5 to 100)' },
    ],
  },
  {
    id: 'schedule',
    num: '05',
    name: 'Schedule',
    Icon: ClockIcon,
    desc: 'Builds a 24-hour food and dose timeline.',
    docketTitle: 'Food and spacing',
    rows: [
      { field: 'Wake time', value: 'Uses wake time (default 07:00)' },
      { field: 'Empty stomach', value: 'Levothyroxine, PPIs: 30 to 60 min pre-meal' },
      { field: 'With meals', value: 'NSAIDs, metformin with meals' },
      { field: 'Window spacing', value: 'Ibuprofen spaced from aspirin' },
    ],
  },
  {
    id: 'report',
    num: '06',
    name: 'Report',
    Icon: BookIcon,
    desc: 'Bundles medicines, risks, and notes.',
    docketTitle: 'Doctor summary',
    rows: [
      { field: 'Your medicines', value: 'Generics, drug class, coverage status' },
      { field: 'Evidence', value: 'Mechanism, guidance, and label basis' },
      { field: 'Notes', value: 'Local notes per medicine' },
      { field: 'Privacy', value: 'Browser only; nothing sent' },
    ],
  },
];

const FAQ_ITEMS = [
  {
    q: 'Is this free?',
    a: 'Yes. No account, no card, no ads.',
  },
  {
    q: 'Does it work with Crocin?',
    a: 'Yes: Crocin and Dolo are paracetamol, Ecosprin is aspirin, and MEDCHECK checks each under its real name.',
  },
  {
    q: 'Does it replace my doctor?',
    a: 'No. Decisions stay with you and your doctor or pharmacist.',
  },
];

function formatSeverityLabel(severity) {
  if (severity === 'high') return { label: 'Critical', cls: 'sev-crit' };
  if (severity === 'moderate') return { label: 'Caution', cls: 'sev-caut' };
  if (severity === 'low') return { label: 'Low', cls: 'sev-caut' };
  return { label: 'Safe', cls: 'sev-safe' };
}

function formatDrugDisplay(name) {
  if (!name) return '';
  return name.charAt(0).toUpperCase() + name.slice(1);
}

export function Landing() {
  const navigate = useNavigate();
  const { medicines, addMedicine, loadPreset, demoPresets } = useMedicine();

  const [inputValue, setInputValue] = useState('');
  const [isScanning, setIsScanning] = useState(false);
  const [showScanResult, setShowScanResult] = useState(false);
  const [scanData, setScanData] = useState({
    status: 'idle', // 'idle' | 'analyzed' | 'fallback' | 'single' | 'none'
    resolved: [],
    unknown: [],
    interactions: [],
    critCount: 0,
    cautCount: 0,
    giScore: null,
    giTier: null,
    summary: '',
  });

  const [activeTab, setActiveTab] = useState(0);
  const medInputRef = useRef(null);

  const handleScanSubmit = async (e) => {
    e.preventDefault();
    const raw = inputValue.trim();
    if (!raw) return;

    setIsScanning(true);

    const tokens = raw
      .split(/[,;\n]+/)
      .map((s) => s.trim())
      .filter(Boolean);

    const seenQueries = new Set();
    const uniqueQueries = [];
    for (const token of tokens) {
      const lower = token.toLowerCase();
      if (!seenQueries.has(lower)) {
        seenQueries.add(lower);
        uniqueQueries.push(token);
      }
    }

    const resolved = [];
    const unknown = [];

    for (const query of uniqueQueries) {
      try {
        const results = await searchMedicines(query);
        if (results && results.length > 0) {
          const match = results[0];
          const rawGen = match.generic_name || match.name;
          const canonical = rawGen.charAt(0).toUpperCase() + rawGen.slice(1).toLowerCase();
          resolved.push({
            query,
            genericName: canonical,
            drugType: match.drug_type || 'otc',
            severity: 'neutral',
          });
        } else {
          unknown.push(query);
        }
      } catch (err) {
        console.warn('Search lookup error for:', query, err);
        unknown.push(query);
      }
    }

    const uniqueResolvedMap = new Map();
    for (const item of resolved) {
      const key = item.genericName.toLowerCase();
      if (!uniqueResolvedMap.has(key)) {
        uniqueResolvedMap.set(key, item);
      }
    }
    const uniqueResolved = Array.from(uniqueResolvedMap.values());

    // Add newly resolved medicines to basket under canonical generic names
    const existingLower = new Set(medicines.map((m) => m.name.toLowerCase()));
    for (const item of uniqueResolved) {
      const lowerKey = item.genericName.toLowerCase();
      if (!existingLower.has(lowerKey)) {
        existingLower.add(lowerKey);
        addMedicine(item.genericName, item.drugType);
      }
    }

    if (uniqueResolved.length >= 2) {
      try {
        const namesToAnalyze = uniqueResolved.map((m) => m.genericName);
        const checkResult = await checkMedicines(namesToAnalyze);

        const interactions = (checkResult.interactions || []).filter((ix) => ix.severity !== 'none');
        const critCount = interactions.filter((ix) => ix.severity === 'high').length;
        const cautCount = interactions.filter((ix) => ix.severity === 'moderate').length;
        const giScore = checkResult.composite_gi_score ?? null;
        const giTier = checkResult.composite_gi_tier ?? null;

        const resolvedWithSeverity = uniqueResolved.map((m) => {
          const lower = m.genericName.toLowerCase();
          const related = interactions.filter(
            (ix) => ix.drug_a.toLowerCase() === lower || ix.drug_b.toLowerCase() === lower
          );
          let severity = 'safe';
          if (related.some((ix) => ix.severity === 'high')) {
            severity = 'crit';
          } else if (related.some((ix) => ix.severity === 'moderate')) {
            severity = 'caut';
          }
          return { ...m, severity };
        });

        setScanData({
          status: 'analyzed',
          resolved: resolvedWithSeverity,
          unknown,
          interactions,
          critCount,
          cautCount,
          giScore,
          giTier,
          summary: checkResult.summary || '',
        });
      } catch (analysisErr) {
        console.warn('Real analysis call failed (offline/unreachable):', analysisErr);
        setScanData({
          status: 'fallback',
          resolved: uniqueResolved.map((m) => ({ ...m, severity: 'neutral' })),
          unknown,
          interactions: [],
          critCount: 0,
          cautCount: 0,
          giScore: null,
          giTier: null,
          summary: '',
        });
      }
    } else if (uniqueResolved.length === 1) {
      setScanData({
        status: 'single',
        resolved: uniqueResolved.map((m) => ({ ...m, severity: 'safe' })),
        unknown,
        interactions: [],
        critCount: 0,
        cautCount: 0,
        giScore: null,
        giTier: null,
        summary: '',
      });
    } else {
      setScanData({
        status: 'none',
        resolved: [],
        unknown,
        interactions: [],
        critCount: 0,
        cautCount: 0,
        giScore: null,
        giTier: null,
        summary: '',
      });
    }

    setShowScanResult(true);
    setIsScanning(false);
  };

  const handleOpenFullScan = () => {
    navigate('/app');
  };

  const handleRunExampleCase = () => {
    const sarahPreset = demoPresets.find((p) => p.id === 'sarah-demo') || demoPresets[0];
    if (sarahPreset) {
      loadPreset(sarahPreset);
    }
    navigate('/app');
  };

  const currentTab = CHECKER_CAPABILITIES[activeTab];

  return (
    <div className="landing-page">
      {/* 1. HEADER */}
      <header className="ed-header">
        <div className="ed-wrap ed-nav-inner">
          <a className="ed-brand" href="#top" aria-label="MEDCHECK home">
            <span className="ed-brand-mark" aria-hidden="true">
              <ShieldCrossIcon size={18} />
            </span>
            <span className="ed-wordmark">MEDCHECK</span>
          </a>

          <div className="ed-nav-right">
            <nav className="ed-nav-links" aria-label="Main navigation">
              <a href="#checker">The Checker</a>
              <a href="#example">The Example</a>
              <a href="#questions">Questions</a>
            </nav>

            <Link to="/app" className="ed-btn-outline">
              Open the Safety Dashboard
            </Link>
          </div>
        </div>
      </header>

      <main id="top">
        {/* 2. HERO */}
        <section className="ed-hero" aria-labelledby="hero-heading">
          <div className="ed-wrap ed-hero-grid">
            <div className="ed-hero-main">
              <div className="ed-kicker ed-mono">
                <DocumentIcon size={15} />
                <span>Indian brands included: Crocin, Dolo, Ecosprin</span>
              </div>

              <h1 id="hero-heading">Medication safety, checked against the label.</h1>

              <p className="ed-lede">
                MEDCHECK checks your medicines against OpenFDA prescribing labels and clinical rules: interactions, side
                effects that add up, food and timing clashes, and stomach risk.
              </p>

              <div className="ed-scan-wrap">
                <form onSubmit={handleScanSubmit}>
                  <label htmlFor="medInput" className="ed-scan-label ed-meta">
                    Paste or type medicines (comma, semicolon, or line separated)
                  </label>
                  <div className="ed-scan-box">
                    <input
                      ref={medInputRef}
                      id="medInput"
                      type="text"
                      placeholder="e.g. Warfarin, Aspirin, Ibuprofen or Crocin, Ecosprin"
                      autoComplete="off"
                      value={inputValue}
                      onChange={(e) => setInputValue(e.target.value)}
                      disabled={isScanning}
                      aria-describedby="scanHint"
                    />
                    <button className="ed-btn-ink" type="submit" disabled={isScanning}>
                      {isScanning ? 'Checking' : 'Check labels'}
                    </button>
                  </div>
                </form>

                {isScanning && (
                  <p className="ed-scan-status ed-mono" role="status" aria-live="polite">
                    CHECKING THE LABELS
                  </p>
                )}

                {showScanResult && !isScanning && (
                  <div className="ed-scan-result" role="region" aria-label="Label check summary">
                    <div className="ed-tag-row">
                      {scanData.resolved.map((m, idx) => (
                        <span
                          key={`res-${idx}`}
                          className={`ed-tag ${
                            m.severity === 'crit'
                              ? 'crit'
                              : m.severity === 'caut'
                              ? 'caut'
                              : m.severity === 'safe'
                              ? 'safe'
                              : ''
                          }`}
                        >
                          {m.genericName}
                        </span>
                      ))}
                      {scanData.unknown.map((u, idx) => (
                        <span key={`unk-${idx}`} className="ed-tag unk">
                          ? {u}
                        </span>
                      ))}
                    </div>

                    {scanData.status === 'analyzed' && (
                      <>
                        <div className="ed-scan-summary-bar">
                          <span>{scanData.resolved.length} medicines</span>
                          <span style={{ color: scanData.critCount > 0 ? 'var(--terracotta)' : 'var(--ink)' }}>
                            {scanData.critCount} critical
                          </span>
                          <span style={{ color: scanData.cautCount > 0 ? 'var(--amber)' : 'var(--ink)' }}>
                            {scanData.cautCount} caution
                          </span>
                          <span>
                            Stomach score{' '}
                            {scanData.giScore !== null
                              ? `${scanData.giScore}/100${scanData.giTier ? ` (${scanData.giTier})` : ''}`
                              : 'Unavailable'}
                          </span>
                        </div>

                        <div className="ed-scan-docket-wrap">
                          <table className="ed-scan-docket">
                            <thead>
                              <tr>
                                <th scope="col">Pair</th>
                                <th scope="col">Severity</th>
                                <th scope="col">Finding</th>
                              </tr>
                            </thead>
                            <tbody>
                              {scanData.interactions.length > 0 ? (
                                scanData.interactions.map((ix, idx) => {
                                  const sev = formatSeverityLabel(ix.severity);
                                  return (
                                    <tr key={`${ix.drug_a}-${ix.drug_b}-${idx}`}>
                                      <td style={{ whiteSpace: 'nowrap', fontWeight: 600 }}>
                                        {formatDrugDisplay(ix.drug_a)} + {formatDrugDisplay(ix.drug_b)}
                                      </td>
                                      <td className={sev.cls}>{sev.label}</td>
                                      <td>{ix.mechanism || ix.explanation}</td>
                                    </tr>
                                  );
                                })
                              ) : (
                                <tr>
                                  <td>Analyzed basket</td>
                                  <td className="sev-safe">Safe</td>
                                  <td>
                                    {scanData.summary ||
                                      'No known pairwise interactions detected in verified clinical records.'}
                                  </td>
                                </tr>
                              )}
                            </tbody>
                          </table>
                        </div>
                      </>
                    )}

                    {scanData.status === 'fallback' && (
                      <p className="ed-scan-note">
                        {scanData.resolved.length} medicines resolved and added to your basket. The live interaction
                        check could not finish here; the full check is ready in the dashboard.
                      </p>
                    )}

                    {scanData.status === 'single' && (
                      <p className="ed-scan-note">
                        1 medicine resolved and added to your basket. Add at least two medicines to run pairwise
                        interaction checks, or open the dashboard for its full monograph profile.
                      </p>
                    )}

                    {scanData.status === 'none' && (
                      <p className="ed-scan-note">
                        No catalog matches were found for those entries. Try generic active ingredients or common brands
                        such as Warfarin, Aspirin, Ibuprofen, Crocin, Dolo, or Ecosprin.
                      </p>
                    )}

                    <button type="button" className="ed-btn-outline" onClick={handleOpenFullScan}>
                      Open the full scan
                    </button>
                  </div>
                )}

                <p className="ed-scan-hint ed-meta" id="scanHint">
                  Free, no account required.
                </p>
              </div>
            </div>

            <aside className="ed-brief-sheet" aria-labelledby="brief-heading">
              <div className="ed-brief-head">
                <div>
                  <span className="ed-mono" style={{ color: 'var(--ink-muted)' }}>
                    Index and Sources
                  </span>
                  <h2 id="brief-heading">What the checker reads</h2>
                </div>
                <ShieldCrossIcon size={22} />
              </div>

              <ol className="ed-brief-list">
                {BRIEF_LEDGER_ITEMS.map((item) => {
                  const IconComp = item.Icon;
                  return (
                    <li key={item.num} className="ed-brief-item">
                      <span className="ed-brief-num">{item.num}</span>
                      <span className="ed-brief-icon">
                        <IconComp size={17} />
                      </span>
                      <div>
                        <span className="ed-brief-title">{item.title}</span>
                        <span className="ed-brief-desc">{item.desc}</span>
                      </div>
                    </li>
                  );
                })}
              </ol>
            </aside>
          </div>
        </section>

        {/* 3. THE WORKED EXAMPLE */}
        <section id="example" className="ed-section" aria-labelledby="example-heading">
          <div className="ed-wrap">
            <div className="ed-sec-head">
              <h2 id="example-heading">An example: Warfarin, Aspirin, Ibuprofen</h2>
              <p>Three common medicines, checked pair by pair against their labels.</p>
            </div>

            <div className="ed-docket-wrap">
              <table className="ed-docket-table">
                <thead>
                  <tr>
                    <th scope="col">Pair</th>
                    <th scope="col">Severity</th>
                    <th scope="col">Mechanism</th>
                    <th scope="col">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {WORKED_CASE_ROWS.map((row) => (
                    <tr key={row.pair}>
                      <td className="ed-docket-pair">{row.pair}</td>
                      <td className={row.severityClass}>{row.severityLabel}</td>
                      <td>{row.mechanism}</td>
                      <td className="ed-docket-cite">
                        FDA label:{' '}
                        {row.drugs.map((drug, idx) => (
                          <React.Fragment key={drug}>
                            {idx > 0 && ', '}
                            <a
                              href={`https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=${drug.toLowerCase()}`}
                              target="_blank"
                              rel="noreferrer"
                              className="ed-text-link"
                              style={{
                                display: 'inline',
                                minHeight: 'auto',
                                padding: '0 0 1px',
                                fontSize: 'inherit',
                                letterSpacing: 'inherit',
                                textTransform: 'none',
                              }}
                            >
                              {drug}
                            </a>
                          </React.Fragment>
                        ))}
                      </td>
                    </tr>
                  ))}
                  <tr className="ed-docket-outcome">
                    <td className="ed-docket-pair">Stomach score outcome</td>
                    <td className="sev-crit">High · 100 / 100</td>
                    <td>
                      Baseline 70 (Warfarin 50, Aspirin 75, Ibuprofen 85) plus +25 dual-NSAID and +30 bleed, capped at
                      100.
                    </td>
                    <td className="ed-docket-cite">
                      The labels&apos; warnings on stomach bleeding and ulcers
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <figure className="ed-example-figure">
              <img
                src="/critical-interaction.png"
                alt="MEDCHECK dashboard showing a critical interaction warning"
                loading="lazy"
                decoding="async"
              />
              <figcaption className="ed-meta">
                The same check, in the dashboard.
              </figcaption>
            </figure>

            <p className="ed-docket-cite" style={{ marginTop: '12px', marginBottom: 0 }}>
              The stomach score is MEDCHECK&apos;s label-based risk sum, not a medical measurement.
            </p>
            <p className="ed-docket-cite" style={{ marginTop: '4px', marginBottom: 0 }}>
              If you&apos;re not sure about your own medicines, ask your pharmacist.
            </p>

            <div className="ed-docket-action">
              <button type="button" className="ed-text-link" onClick={handleRunExampleCase}>
                Run this case in the dashboard
              </button>
              <span className="ed-meta" style={{ color: 'var(--ink-muted)' }}>
                A real run through the live checker, 30 Nov 2026, 9:31 pm: 2 Critical, 1 Caution, stomach stress 100
                out of 100.
              </span>
            </div>
          </div>
        </section>

        {/* 4. THE CHECKER (FEATURES) */}
        <section id="checker" className="ed-section" aria-labelledby="checker-heading">
          <div className="ed-wrap">
            <div className="ed-sec-head">
              <h2 id="checker-heading">What MEDCHECK checks</h2>
              <p>Pick a step to see what it does.</p>
            </div>

            <div className="ed-checker-grid">
              <div className="ed-ledger-list" role="tablist" aria-label="Checker capabilities">
                {CHECKER_CAPABILITIES.map((cap, idx) => {
                  const IconComp = cap.Icon;
                  const isActive = activeTab === idx;
                  return (
                    <button
                      key={cap.id}
                      type="button"
                      role="tab"
                      id={`tab-${cap.id}`}
                      aria-selected={isActive}
                      aria-controls={`panel-${cap.id}`}
                      className={`ed-ledger-tab ${isActive ? 'active' : ''}`}
                      onClick={() => setActiveTab(idx)}
                    >
                      <span className="ed-ledger-num">{cap.num}</span>
                      <span className="ed-ledger-icon">
                        <IconComp size={17} />
                      </span>
                      <span>
                        <span className="ed-ledger-title">{cap.name}</span>
                        <span className="ed-ledger-desc">{cap.desc}</span>
                      </span>
                    </button>
                  );
                })}
              </div>

              <div
                className="ed-specimen-sheet"
                role="tabpanel"
                id={`panel-${currentTab.id}`}
                aria-labelledby={`tab-${currentTab.id}`}
              >
                <div key={currentTab.id} className="ed-specimen-body">
                  <div className="ed-specimen-header">
                    <span className="ed-mono">{currentTab.name}</span>
                    <currentTab.Icon size={18} />
                  </div>

                  <h3 className="ed-specimen-title">{currentTab.docketTitle}</h3>

                  <div className="ed-specimen-table-wrap">
                    <table className="ed-specimen-table">
                      <tbody>
                        {currentTab.rows.map((r) => (
                          <tr key={r.field}>
                            <th scope="row">{r.field}</th>
                            <td>{r.value}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {currentTab.footerNote && <p className="ed-specimen-foot">{currentTab.footerNote}</p>}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 5. MODES: QUICK CHECK AND DETAILED VIEW */}
        <section id="modes" className="ed-section" aria-labelledby="modes-heading">
          <div className="ed-wrap">
            <div className="ed-sec-head">
              <h2 id="modes-heading">Quick check and Detailed view</h2>
              <p>Two ways to use it.</p>
            </div>

            <div className="ed-modes-grid">
              <article className="ed-mode-sheet forest-top ed-mode-primary">
                <div className="ed-mode-head">
                  <span className="ed-tag safe">Start here</span>
                  <ShieldIcon size={18} />
                </div>
                <h3>Quick check</h3>
                <p className="ed-mode-lede">
                  Clear flags and a schedule without reading labels.
                </p>

                <ul
                  style={{
                    listStyle: 'none',
                    margin: 0,
                    padding: 0,
                    borderTop: '1px solid var(--rule-mid)',
                  }}
                >
                  <li
                    style={{
                      padding: '12px 0',
                      borderBottom: '1px solid var(--rule)',
                      fontSize: '0.92rem',
                      lineHeight: 1.55,
                    }}
                  >
                    Checks pairs and scores stomach stress automatically.
                  </li>
                  <li
                    style={{
                      padding: '12px 0',
                      borderBottom: '1px solid var(--rule)',
                      fontSize: '0.92rem',
                      lineHeight: 1.55,
                    }}
                  >
                    Review flags and follow your timing plan.
                  </li>
                  <li style={{ padding: '12px 0 0', fontSize: '0.92rem', lineHeight: 1.55 }}>
                    Your basket and wake time stay private.
                  </li>
                </ul>
              </article>

              <article className="ed-mode-sheet">
                <div className="ed-mode-head">
                  <h3 style={{ margin: 0 }}>Detailed view</h3>
                  <BalanceIcon size={18} />
                </div>
                <p className="ed-mode-lede">
                  Inspect mechanisms, sources, and coverage directly.
                </p>

                <ul
                  style={{
                    listStyle: 'none',
                    margin: '0 0 16px',
                    padding: '14px 0',
                    borderTop: '1px solid var(--rule-mid)',
                    borderBottom: '1px solid var(--rule)',
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
                    gap: '10px 20px',
                    fontSize: '0.92rem',
                    lineHeight: 1.5,
                  }}
                >
                  <li style={{ padding: '8px 10px', backgroundColor: 'var(--paper)', border: '1px solid var(--rule)' }}>
                    The interaction matrix
                  </li>
                  <li style={{ padding: '8px 10px', backgroundColor: 'var(--paper)', border: '1px solid var(--rule)' }}>
                    How side effects add up
                  </li>
                  <li style={{ padding: '8px 10px', backgroundColor: 'var(--paper)', border: '1px solid var(--rule)' }}>
                    A page for each medicine
                  </li>
                  <li style={{ padding: '8px 10px', backgroundColor: 'var(--paper)', border: '1px solid var(--rule)' }}>
                    The sources behind every flag
                  </li>
                </ul>

                <p style={{ margin: 0, fontSize: '0.9rem', color: 'var(--ink-muted)', lineHeight: 1.55 }}>
                  Edit medicines, add notes, print the doctor summary.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* 7. QUESTIONS (FAQ) */}
        <section id="questions" className="ed-section" aria-labelledby="questions-heading">
          <div className="ed-wrap">
            <div className="ed-sec-head">
              <h2 id="questions-heading">Common questions</h2>
            </div>

            <div className="ed-faq-list">
              {FAQ_ITEMS.map((item) => (
                <details key={item.q} className="ed-faq-item">
                  <summary>
                    <span>{item.q}</span>
                    <span className="ed-faq-toggle" aria-hidden="true" />
                  </summary>
                  <div className="ed-faq-answer">{item.a}</div>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* 8. FINAL BLOCK */}
        <section className="ed-final-section" aria-labelledby="final-heading">
          <div className="ed-wrap">
            <div className="ed-final-panel">
              <div className="ed-final-content">
                <div className="ed-mono">Ready to verify</div>
                <h2 id="final-heading">Check your medicines against the label.</h2>
                <Link to="/app" className="ed-btn-parchment">
                  Check my medicines
                </Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* 9. FOOTER */}
      <footer className="ed-footer">
        <div className="ed-wrap">
          <div className="ed-footer-top">
            <a className="ed-brand" href="#top" aria-label="MEDCHECK top">
              <span className="ed-brand-mark" aria-hidden="true">
                <ShieldCrossIcon size={18} />
              </span>
              <span className="ed-wordmark">MEDCHECK</span>
            </a>

            <nav className="ed-footer-links" aria-label="Footer navigation">
              <a href="#checker">The Checker</a>
              <a href="#example">The Example</a>
              <a href="#questions">Questions</a>
              <Link to="/app">Safety Dashboard</Link>
              <Link to="/explorer">Drug Explorer</Link>
              <Link to="/how-it-works">How it works</Link>
              <Link to="/privacy">Privacy</Link>
              <Link to="/terms">Terms</Link>
            </nav>
          </div>

          <Disclaimer variant="footer" />

          <p className="ed-footer-meta">
            MEDCHECK
          </p>
        </div>
      </footer>
    </div>
  );
}
export default Landing;
