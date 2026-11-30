import React from 'react';
import { LegalPage, RepoIssueLink } from '../components/LegalPage';

const SECTIONS = [
  {
    heading: 'Using MEDCHECK without an account',
    paragraphs: [
      'You can use MEDCHECK as a guest. The server creates a temporary guest session so the checker can run, and guest sessions are deleted automatically after 30 days.',
      'Your medicine basket, your wake time and your personal notes are stored in your browser, on your device. They are not attached to your name.',
      'When you run a check, the medicine names are sent to our server to be analysed and the result is sent back. Results for a pair of medicines may be cached so the same check runs faster for everyone; the cache holds medicine pairs and their results, not who asked.',
    ],
  },
  {
    heading: 'If you create an account',
    paragraphs: [
      'We store your email address and a hashed version of your password. Your password is never stored in plain text.',
      'When you set a password, we check it against known data breaches using the Have I Been Pwned service. Only the first five characters of a one-way hash of the password are sent. Your password itself never leaves our server.',
    ],
  },
  {
    heading: 'The Assistant',
    paragraphs: [
      'When you ask the Assistant a question, your question and the medicine name are sent to our AI provider, Groq, which writes the plain-language summary. Please do not type personal health details, names or addresses into the Assistant.',
    ],
  },
  {
    heading: 'If something breaks',
    paragraphs: [
      'If the app runs into an error in your browser, it may send us the error message and a technical trace of what the code was doing, so we can fix it. These reports do not include your medicines or your account details.',
    ],
  },
  {
    heading: 'What we never do',
    paragraphs: [
      'MEDCHECK has no advertising and no advertising trackers. We do not sell personal data, and we do not share it with advertisers.',
    ],
  },
  {
    heading: 'Your choices',
    paragraphs: [
      <>
        You can remove your basket and notes at any time by clearing this site&apos;s data in your browser. To ask for a registered account to be deleted, or to ask anything about privacy, open an issue at <RepoIssueLink />.
      </>,
    ],
  },
];

/**
 * Privacy policy page.
 */
export function Privacy() {
  return (
    <LegalPage
      title="Privacy"
      intro="MEDCHECK is a free medicine safety checker. This page says what data it uses, in plain words."
      sections={SECTIONS}
      lastUpdated="Last updated 30 November 2026."
    />
  );
}

export default Privacy;
