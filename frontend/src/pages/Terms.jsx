import React from 'react';
import { LegalPage, RepoIssueLink } from '../components/LegalPage';

const SECTIONS = [
  {
    heading: 'What MEDCHECK is',
    paragraphs: [
      'MEDCHECK checks medicines against US FDA prescribing labels and its own clinical rules, and flags interactions, side effects that add up, food and timing conflicts, and stomach risk. It is an information tool.',
      'MEDCHECK is not a doctor, a pharmacist or a medical service. It does not diagnose, and it does not prescribe.',
    ],
  },
  {
    heading: 'Emergencies',
    paragraphs: [
      'In an emergency, call 112 in India, or your local emergency number. Do not rely on MEDCHECK in an emergency.',
    ],
  },
  {
    heading: 'Your decisions',
    paragraphs: [
      'Never start, stop or change a medicine based only on MEDCHECK. Talk to your doctor or pharmacist first. The doctor summary exists to help that conversation.',
    ],
  },
  {
    heading: 'Limits of the information',
    paragraphs: [
      'Labels and rules can be incomplete or out of date. When MEDCHECK cannot verify a medicine, it says so. A result that finds no interactions means none are recorded in our sources. It is not a guarantee that a combination is safe.',
    ],
  },
  {
    heading: 'Using the service',
    paragraphs: [
      'MEDCHECK is free for personal use, for your own medicines and for people you care for. Please do not misuse the service, try to break it, or copy its data at a scale that harms other users.',
    ],
  },
  {
    heading: 'Sources',
    paragraphs: [
      'Label data comes from OpenFDA, a public service of the US Food and Drug Administration. Indian ban information comes from CDSCO notifications. Brand names belong to their owners, and naming a brand is not an endorsement.',
    ],
  },
  {
    heading: 'Responsibility',
    paragraphs: [
      'We work to keep the information accurate, but we cannot guarantee it. You use MEDCHECK at your own discretion, and we are not responsible for decisions made using it.',
    ],
  },
  {
    heading: 'Changes and contact',
    paragraphs: [
      <>
        We may update these terms; the date below shows the latest version. Questions: open an issue at <RepoIssueLink />.
      </>,
    ],
  },
];

/**
 * Terms of use page.
 */
export function Terms() {
  return (
    <LegalPage
      title="Terms of use"
      intro="By using MEDCHECK you agree to these terms. They are written in plain words."
      sections={SECTIONS}
      lastUpdated="Last updated 30 November 2026."
    />
  );
}

export default Terms;
