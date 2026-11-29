import React, { useCallback } from 'react';
import { useMedicine } from '../context/MedicineContext';
import { useModalDismiss } from '../hooks/useModalDismiss';
import {
  CloseIcon,
  ShieldIcon,
  WarningIcon,
  CheckIcon,
  InfoIcon,
  PillIcon,
  FoodIcon,
} from '../pages/landing-icons';

function contributorTagClass(tier) {
  if (tier === 'high') return 'ed-tag-crit';
  if (tier === 'moderate') return 'ed-tag-caut';
  if (tier === 'gentle') return 'ed-tag-safe';
  return '';
}

export function StomachGuardianModal() {
  const {
    stomachModalOpen,
    setStomachModalOpen,
    results,
    resultsStale,
  } = useMedicine();

  const closeModal = useCallback(() => setStomachModalOpen(false), [setStomachModalOpen]);
  const dialogRef = useModalDismiss(stomachModalOpen, closeModal);

  if (!stomachModalOpen) return null;

  const activeResults = results && !resultsStale ? results : null;
  const giScore = activeResults?.composite_gi_score ?? 0;
  const giTier = activeResults?.composite_gi_tier || 'gentle';
  const contributors = activeResults?.composite_gi_contributors || [];
  const recommendations = activeResults?.composite_gi_recommendations || [];

  const baseContributors = contributors.filter((c) =>
    c.kind ? c.kind === 'base' : !/penalty|hazard|credit/i.test(c.drug || '')
  );
  const synergyContributors = contributors.filter((c) =>
    c.kind ? c.kind === 'synergy' : /penalty|hazard|credit/i.test(c.drug || '')
  );
  const verifiedBase = baseContributors.filter((c) => c.tier !== 'unknown');
  const hasUnknownBase = baseContributors.some((c) => c.tier === 'unknown');
  const baseSum = verifiedBase.reduce((acc, c) => acc + (Number(c.score_impact) || 0), 0);
  const baseAverage = verifiedBase.length > 0 ? Math.floor(baseSum / verifiedBase.length) : 0;
  const synergySum = synergyContributors.reduce((acc, c) => acc + (Number(c.score_impact) || 0), 0);
  const uncappedTotal = baseAverage + synergySum;
  const isCappedAt100 = giTier !== 'unknown' && uncappedTotal > 100 && giScore === 100;
  const isFloored = giTier !== 'unknown' && uncappedTotal < giScore;

  let scoreColor = '#2d4a22';
  let tierLabel = 'Gentle / Minimal Risk';
  if (giTier === 'unknown') {
    scoreColor = '#57534a';
    tierLabel = 'Insufficient data to assess GI risk';
  } else if (giScore > 60) {
    scoreColor = '#8b2500';
    tierLabel = 'High Gastrointestinal Burden';
  } else if (giScore > 30) {
    scoreColor = '#8a5300';
    tierLabel = 'Moderate Stomach Irritation Risk';
  }

  return (
    <div
      className="ed-modal fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6 bg-[#1a1a18]/55 overflow-y-auto"
      onClick={(e) => {
        if (e.target === e.currentTarget) closeModal();
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="stomach-modal-title"
        aria-describedby="stomach-modal-subtitle"
        tabIndex={-1}
        className="max-w-2xl w-full max-h-[90vh] flex flex-col p-0 overflow-hidden outline-none bg-[#f8f6f0] border border-[#1a1a18] border-t-[3px] border-t-[#1a1a18]"
      >
        {/* Top Bar */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[#b7b09d] bg-[#f0ede1]">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 border border-[#1a1a18] bg-[#f8f6f0] text-[#8a5300] flex items-center justify-center shrink-0">
              <ShieldIcon size={18} />
            </div>
            <div>
              <h2
                id="stomach-modal-title"
                className="font-newsreader text-[22px] font-semibold text-[#1a1a18] leading-tight"
              >
                Stomach Guardian Score Breakdown
              </h2>
              <p id="stomach-modal-subtitle" className="font-ibm-mono text-[11px] text-[#57534a] mt-0.5">
                Your stomach stress score, explained
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={closeModal}
            aria-label="Close Stomach Guardian score breakdown"
            className="w-11 h-11 border border-[#b7b09d] bg-[#f8f6f0] text-[#1a1a18] hover:border-[#1a1a18] hover:bg-[#ece7d5] flex items-center justify-center transition-colors cursor-pointer shrink-0"
          >
            <CloseIcon size={15} />
          </button>
        </div>

        {/* Modal Content */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5 bg-[#f8f6f0] font-ibm-serif">
          {!activeResults ? (
            <div className="p-8 text-center flex flex-col items-center justify-center space-y-2.5 bg-[#f0ede1] border border-[#b7b09d]">
              <ShieldIcon size={24} className="text-[#57534a]" />
              <h3 className="font-newsreader text-lg font-semibold text-[#1a1a18]">
                Run an analysis to see your score
              </h3>
              <p className="text-xs text-[#57534a] max-w-sm font-ibm-serif leading-relaxed">
                Add medicines to your basket and run a safety analysis to calculate your stomach risk score.
              </p>
            </div>
          ) : (
            <>
              {/* Plain-language score notice */}
              <div className="p-3.5 bg-[#f0ede1] border border-[#b7b09d] text-xs text-[#2d2b26] leading-relaxed flex items-start gap-2.5">
                <InfoIcon size={15} className="text-[#1a1a18] mt-0.5 shrink-0" />
                <p>
                  <strong className="font-semibold text-[#1a1a18]">Our own score:</strong> This 0 to 100 score is MEDCHECK&apos;s own way of adding up stomach stress from how your medicines work (for example, two COX-1 painkillers together, a blood thinner adding bleeding risk, or a stomach protector lowering the risk). It is not a clinical standard or a medical measurement. Use it as a starting point for a talk with your pharmacist, not as a diagnosis.
                </p>
              </div>

              {/* Main Score Hero Card */}
              <div className="bg-[#f0ede1] border border-[#b7b09d] p-5 flex flex-col sm:flex-row items-center justify-between gap-4">
                <div>
                  <span className="font-ibm-mono text-[11px] text-[#57534a] uppercase block font-medium tracking-[0.08em]">
                    Cumulative Stomach Score
                  </span>
                  <div className="flex items-baseline gap-1 mt-1">
                    {giTier === 'unknown' ? (
                      <span className="font-newsreader text-[28px] font-semibold text-[#57534a] leading-none">
                        --
                      </span>
                    ) : (
                      <>
                        <span className="font-newsreader text-[28px] font-semibold tabular-nums leading-none" style={{ color: scoreColor }}>
                          {giScore}
                        </span>
                        <span className="font-ibm-mono text-[14px] text-[#57534a] leading-none">/ 100</span>
                      </>
                    )}
                  </div>
                  <p className="text-sm font-semibold text-[#1a1a18] mt-1">{tierLabel}</p>
                </div>

                <div className="w-full sm:w-1/2 space-y-1.5">
                  <div className="flex justify-between font-ibm-mono text-[11px] text-[#57534a]">
                    <span>Gentle (0)</span>
                    <span>Moderate (30)</span>
                    <span>Critical (60+)</span>
                  </div>
                  <div className="h-2 bg-[#ece7d5] border border-[#b7b09d] overflow-hidden">
                    <div
                      className="w-full h-full origin-left transition-transform duration-300"
                      style={{
                        transform: `scaleX(${Math.min(giScore, 100) / 100})`,
                        backgroundColor: scoreColor,
                      }}
                    />
                  </div>
                  <span className="font-ibm-mono text-[11px] text-[#57534a] block text-right">
                    Based on COX-1 inhibition &amp; gastric erosion kinetics
                  </span>
                </div>
              </div>

              {/* Score Breakdown Ledger */}
              <div className="space-y-3">
                <h3 className="font-newsreader text-[18px] font-semibold text-[#1a1a18] border-b border-[#b7b09d] pb-1.5">
                  How the Score Adds Up
                </h3>

                {contributors.length === 0 ? (
                  <div className="text-xs text-[#57534a] italic p-3 bg-[#f0ede1] border border-[#d5cfc0]">
                    No medications loaded in basket.
                  </div>
                ) : (
                  <div className="border border-[#b7b09d] bg-[#f8f6f0] divide-y divide-[#d5cfc0]">
                    {baseContributors.map((c, idx) => (
                      <div key={`base-${c.drug}-${idx}`} className="p-3.5 flex items-center justify-between gap-3">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <div className="w-7 h-7 bg-[#f0ede1] border border-[#b7b09d] flex items-center justify-center text-[#1a1a18] shrink-0">
                            <PillIcon size={14} />
                          </div>
                          <div className="min-w-0">
                            <span className="font-newsreader font-semibold text-[16px] text-[#1a1a18]">{c.drug}</span>
                            <span className="text-xs text-[#57534a] block leading-relaxed">
                              {c.mechanism_short || 'Stomach stress'}
                            </span>
                          </div>
                        </div>

                        <div className="text-right shrink-0">
                          <span className="font-ibm-mono text-xs text-[#1a1a18] block font-medium tabular-nums mb-1">
                            {c.tier === 'unknown' ? '--' : `${c.score_impact} pts`}
                          </span>
                          <span className={`ed-tag ${contributorTagClass(c.tier)}`}>
                            {c.tier}
                          </span>
                        </div>
                      </div>
                    ))}

                    {verifiedBase.length > 0 && giTier !== 'unknown' && (
                      <div className="p-3.5 flex items-center justify-between gap-3 bg-[#f0ede1]">
                        <div className="min-w-0">
                          <span className="font-newsreader font-semibold text-[16px] text-[#1a1a18] block">
                            Average stomach stress
                          </span>
                          <span className="text-xs text-[#57534a] block leading-relaxed">
                            Mean of {verifiedBase.length} verified medicine{verifiedBase.length === 1 ? '' : 's'}
                            {baseSum % verifiedBase.length !== 0 ? ', rounded down' : ''}
                            {hasUnknownBase ? ' (unverified excluded)' : ''}
                          </span>
                        </div>

                        <div className="text-right shrink-0">
                          <span className="font-ibm-mono text-xs text-[#1a1a18] font-semibold tabular-nums">
                            {baseAverage} pts
                          </span>
                        </div>
                      </div>
                    )}

                    {synergyContributors.map((c, idx) => (
                      <div key={`synergy-${c.drug}-${idx}`} className="p-3.5 flex items-center justify-between gap-3">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <div className="w-7 h-7 bg-[#f0ede1] border border-[#b7b09d] flex items-center justify-center text-[#1a1a18] shrink-0">
                            <ShieldIcon size={14} />
                          </div>
                          <div className="min-w-0">
                            <span className="font-newsreader font-semibold text-[16px] text-[#1a1a18]">{c.drug}</span>
                            <span className="text-xs text-[#57534a] block leading-relaxed">
                              {c.mechanism_short || 'Combination adjustment'}
                            </span>
                          </div>
                        </div>

                        <div className="text-right shrink-0">
                          <span className="font-ibm-mono text-xs text-[#1a1a18] block font-medium tabular-nums mb-1">
                            {c.score_impact > 0 ? `+${c.score_impact}` : c.score_impact} pts
                          </span>
                          <span className={`ed-tag ${contributorTagClass(c.tier)}`}>
                            {c.tier}
                          </span>
                        </div>
                      </div>
                    ))}

                    <div className="p-3.5 flex items-center justify-between gap-3 bg-[#ece7d5] border-t-2 border-t-[#1a1a18]">
                      <div className="min-w-0">
                        <span className="font-newsreader font-semibold text-[16px] text-[#1a1a18] block">
                          Total Stomach Guardian Score
                        </span>
                        {isCappedAt100 && (
                          <span className="font-ibm-mono text-[11px] text-[#8b2500] block mt-0.5">
                            Uncapped total {uncappedTotal}, capped at 100
                          </span>
                        )}
                        {isFloored && (
                          <span className="font-ibm-mono text-[11px] text-[#57534a] block mt-0.5">
                            Calculated total {uncappedTotal}, minimum score {giScore}
                          </span>
                        )}
                      </div>

                      <div className="text-right shrink-0">
                        <span className="font-ibm-mono text-sm font-semibold tabular-nums block mb-1" style={{ color: scoreColor }}>
                          {giTier === 'unknown' ? '--' : `${giScore} / 100`}
                        </span>
                        <span className={`ed-tag ${contributorTagClass(giTier)}`}>
                          {giTier}
                        </span>
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Clinical Mitigations & Best Practices */}
              <div className="space-y-3 pt-1">
                <h3 className="font-newsreader text-[18px] font-semibold text-[#1a1a18] border-b border-[#b7b09d] pb-1.5 flex items-center gap-2">
                  <FoodIcon size={16} className="text-[#1a1a18]" />
                  <span>Evidence-Based Stomach Protection Strategies</span>
                </h3>

                {recommendations.length > 0 && (
                  <div className="space-y-2">
                    <span className="font-ibm-mono text-[11px] text-[#57534a] uppercase font-medium tracking-[0.07em] block">
                      For your current basket
                    </span>
                    <ul className="space-y-1.5">
                      {recommendations.map((rec, idx) => {
                        const isCritical = rec.toLowerCase().startsWith('critical');
                        return (
                          <li
                            key={`${idx}-${rec.slice(0, 40)}`}
                            className={`p-3 text-xs leading-relaxed flex items-start gap-2.5 ${
                              isCritical
                                ? 'ed-notice-crit font-semibold'
                                : 'bg-[#f0ede1] border border-[#d5cfc0] text-[#2d2b26]'
                            }`}
                          >
                            {isCritical ? (
                              <WarningIcon size={15} className="mt-0.5 shrink-0" />
                            ) : (
                              <InfoIcon size={15} className="mt-0.5 shrink-0 text-[#57534a]" />
                            )}
                            <span>{rec}</span>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}

                <span className="font-ibm-mono text-[11px] text-[#57534a] uppercase font-medium tracking-[0.07em] block pt-1">
                  General guidance
                </span>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div className="p-3.5 bg-[#f0ede1] border border-[#b7b09d] text-xs space-y-1.5">
                    <div className="flex items-center gap-1.5 font-semibold text-[#1a1a18] font-newsreader text-sm">
                      <CheckIcon size={14} className="text-[#2d4a22]" />
                      <span>Meal Administration</span>
                    </div>
                    <p className="text-xs text-[#2d2b26] leading-relaxed">
                      Take stomach-irritating pain relievers (NSAIDs) during or immediately following meals when directed to buffer stomach acid.
                    </p>
                  </div>

                  <div className="p-3.5 bg-[#f0ede1] border border-[#b7b09d] text-xs space-y-1.5">
                    <div className="flex items-center gap-1.5 font-semibold text-[#1a1a18] font-newsreader text-sm">
                      <CheckIcon size={14} className="text-[#2d4a22]" />
                      <span>Acid-Reducing Co-therapy</span>
                    </div>
                    <p className="text-xs text-[#2d2b26] leading-relaxed">
                      When high-risk pain relievers or blood thinners are required, prescribers sometimes add a stomach protector (PPI or H2 blocker).
                    </p>
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
export default StomachGuardianModal;
