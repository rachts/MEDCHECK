import React, { useEffect } from 'react';
import { Navbar } from '../components/Navbar';
import { Footer } from '../components/Footer';
import './app-editorial.css';

const CHECK_STEPS = [
  'You type brand or generic names. MEDCHECK resolves each one to its active ingredient: Crocin becomes paracetamol, Ecosprin becomes aspirin, Combiflam becomes ibuprofen plus paracetamol.',
  'Every pair is checked against the rule table below. Pairs that are not in the table are checked against the warning sections of the two FDA labels; a flag raised that way is marked as coming from label text.',
  'Food and timing rules are applied, and a 24-hour schedule is built around your wake time.',
  'If a medicine cannot be verified, the result says so and is not marked safe.',
];

const RULE_ROWS = [
  {
    pair: 'Warfarin + Aspirin',
    severity: 'Critical',
    source: 'FDA Black Box Warning; CHEST Antithrombotic Guidelines',
  },
  {
    pair: 'Warfarin + Ibuprofen',
    severity: 'Critical',
    source: 'FDA Black Box Warning; Lexicomp Drug Interactions',
  },
  {
    pair: 'Metformin + Alcohol',
    severity: 'Critical',
    source: 'FDA Black Box Warning (metformin)',
  },
  {
    pair: 'Omeprazole + Clopidogrel',
    severity: 'Critical',
    source: 'FDA Drug Safety Warning; ACC/AHA Clopidogrel Guidelines',
  },
  {
    pair: 'Lisinopril + Potassium',
    severity: 'Critical',
    source: 'KDIGO Guideline for Hypertension in CKD',
  },
  {
    pair: 'Ciprofloxacin + Theophylline',
    severity: 'Critical',
    source: 'FDA Boxed Warning; Chest Pulmonary Pharmacology',
  },
  {
    pair: 'Atorvastatin + Clarithromycin',
    severity: 'Critical',
    source: 'FDA Drug Safety Communication; Circulation Statin Safety Panel',
  },
  {
    pair: 'Aspirin + Ibuprofen',
    severity: 'Caution',
    source: 'FDA Drug Safety Communication; Circulation Journal',
  },
  {
    pair: 'Paracetamol + Alcohol',
    severity: 'Caution',
    source: 'FDA Acetaminophen Warning; Hepatology Guidelines',
  },
  {
    pair: 'Ibuprofen + Alcohol',
    severity: 'Caution',
    source: 'Lexicomp; British National Formulary',
  },
  {
    pair: 'Aspirin + Alcohol',
    severity: 'Caution',
    source: 'FDA OTC Labeling Requirements',
  },
  {
    pair: 'Atorvastatin + Alcohol',
    severity: 'Caution',
    source: 'AHA/ACC Cholesterol Clinical Guidelines',
  },
  {
    pair: 'Lisinopril + Ibuprofen',
    severity: 'Caution',
    source: 'KDIGO Guidelines',
  },
  {
    pair: 'Metoprolol + Amlodipine',
    severity: 'Caution',
    source: 'AHA Hypertension Management Guidelines',
  },
  {
    pair: 'Levothyroxine + Omeprazole',
    severity: 'Caution',
    source: 'American Thyroid Association Guidelines',
  },
  {
    pair: 'Paracetamol + Warfarin',
    severity: 'Caution',
    source: 'CHEST Anticoagulation Guidelines; Pharmacotherapy Review',
  },
  {
    pair: 'Paracetamol + Amoxicillin',
    severity: 'Safe',
    source: 'Clinical Pharmacology Standard Reference',
  },
];

const STOMACH_ADJUSTMENTS = [
  "Two NSAID painkillers together (for example aspirin with ibuprofen): +25 points, because both block the stomach's protective prostaglandins.",
  'A blood thinner together with an NSAID: +30 points, because clotting and the stomach lining are weakened at the same time. Labels put the rise in serious stomach bleeding at roughly 3 to 5 times.',
  'A PPI acid reducer in the list (for example omeprazole): minus 20 points, because lowering stomach acid protects against NSAID ulcers.',
];

const NOT_COVERED_ITEMS = [
  'Doses. MEDCHECK never says how much of a medicine to take.',
  "Children's dosing.",
  "Pregnancy and breastfeeding, beyond what a medicine's own label says.",
  'Kidney or liver problems, which change what is safe and need your full history.',
  'Medicines outside its records. These are flagged as unverified, never silently passed.',
  'Non-Indian labels. Label data is from the US FDA; Indian-specific information is limited to the CDSCO banned list (726 entries, each with its notification number and date) and a reference catalogue of 222,664 Indian products, which carries no safety check.',
];

function severityTagClass(severity) {
  if (severity === 'Critical') return 'ed-tag-crit';
  if (severity === 'Caution') return 'ed-tag-caut';
  return 'ed-tag-safe';
}

/**
 * Plain-language explanation of how MEDCHECK runs checks, its rule table, and score limits.
 */
export function HowItWorks() {
  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);

  return (
    <div className="ed-app min-h-screen flex flex-col bg-[#f8f6f0] text-[#1a1a18]">
      <Navbar />

      <main className="pt-20 flex-1 flex flex-col">
        <article className="py-12 sm:py-16 px-4 sm:px-8 max-w-5xl mx-auto w-full text-left font-ibm-serif">
          <div className="max-w-3xl">
            <h1 className="font-newsreader text-[36px] sm:text-[44px] font-medium tracking-[-0.015em] text-[#1a1a18] mb-4 leading-[1.1]">
              How it works
            </h1>

            <p className="font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed pb-6 mb-8 border-b border-[#d5cfc0]">
              No AI guesses. A check runs the same way every time: names are resolved, pairs are looked up in a written rule table and in FDA label text, and the stomach score is added up from published points. This page shows the workings.
            </p>
          </div>

          <div className="space-y-10">
            <section className="max-w-3xl">
              <h2 className="font-newsreader text-[22px] font-semibold text-[#1a1a18] leading-tight mb-3">
                How a check runs
              </h2>
              <ol className="list-decimal pl-5 space-y-3 font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed marker:font-ibm-mono marker:text-[13px] marker:text-[#8b2500] marker:font-semibold">
                {CHECK_STEPS.map((step, index) => (
                  <li key={index} className="pl-1">
                    {step}
                  </li>
                ))}
              </ol>
            </section>

            <section className="space-y-4">
              <div className="max-w-3xl space-y-2.5">
                <h2 className="font-newsreader text-[22px] font-semibold text-[#1a1a18] leading-tight">
                  The rule table
                </h2>
                <p className="font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed">
                  Seventeen pairs are written out by hand, each with a mechanism, guidance and a named source. The table was last reviewed on 23 August 2026. Every result in the app shows the source for the pairs it flags.
                </p>
              </div>

              <div className="ed-sheet overflow-x-auto">
                <table className="ed-docket-table min-w-[540px]">
                  <thead>
                    <tr>
                      <th scope="col">Pair</th>
                      <th scope="col">Severity</th>
                      <th scope="col">Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    {RULE_ROWS.map((row) => (
                      <tr key={row.pair}>
                        <td className="font-newsreader text-[16px] font-semibold text-[#1a1a18] whitespace-nowrap">
                          {row.pair}
                        </td>
                        <td className="whitespace-nowrap">
                          <span className={`ed-tag ${severityTagClass(row.severity)} font-semibold`}>
                            {row.severity}
                          </span>
                        </td>
                        <td className="font-ibm-serif text-[14px] text-[#2d2b26] leading-relaxed">
                          {row.source}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <p className="max-w-3xl font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed">
                Pairs not listed here are still checked against FDA label warnings, as described above.
              </p>
            </section>

            <section className="max-w-3xl space-y-3">
              <h2 className="font-newsreader text-[22px] font-semibold text-[#1a1a18] leading-tight">
                The stomach score, point by point
              </h2>
              <p className="font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed">
                Each medicine starts with its own stomach score, set from its label warnings. Fourteen common medicines have hand-set scores, each with the reason written next to it in the app. Three adjustments are then applied:
              </p>
              <ul className="space-y-2.5 font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed">
                {STOMACH_ADJUSTMENTS.map((item, index) => (
                  <li key={index} className="flex items-start gap-3">
                    <span className="w-1.5 h-1.5 bg-[#8b2500] shrink-0 mt-[10px]" aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
              <p className="font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed">
                The total is capped between 5 and 100. In the dashboard, every point is listed under the medicine or warning that added it. The score is MEDCHECK&apos;s own summary of label warnings. It is not a clinical measurement.
              </p>
            </section>

            <section className="max-w-3xl space-y-3">
              <h2 className="font-newsreader text-[22px] font-semibold text-[#1a1a18] leading-tight">
                What MEDCHECK does not cover
              </h2>
              <ul className="space-y-2.5 font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed">
                {NOT_COVERED_ITEMS.map((item, index) => (
                  <li key={index} className="flex items-start gap-3">
                    <span className="w-1.5 h-1.5 bg-[#8b2500] shrink-0 mt-[10px]" aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
              <p className="font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed">
                If you&apos;re not sure, ask your pharmacist.
              </p>
            </section>
          </div>

          <p className="max-w-3xl font-ibm-mono text-[11px] text-[#57534a] mt-10 pt-5 border-t border-[#d5cfc0]">
            Rules last reviewed 23 August 2026. Page last updated 30 November 2026.
          </p>
        </article>
      </main>

      <Footer />
    </div>
  );
}

export default HowItWorks;
