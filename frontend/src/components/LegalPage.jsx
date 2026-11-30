import React, { useEffect } from 'react';
import { Navbar } from './Navbar';
import { Footer } from './Footer';
import '../pages/app-editorial.css';

/**
 * External link to the MEDCHECK GitHub repository for user inquiries.
 */
export function RepoIssueLink() {
  return (
    <a
      href="https://github.com/rachts/MEDCHECK"
      target="_blank"
      rel="noopener noreferrer"
      className="text-[#1a1a18] hover:text-[#8b2500] underline underline-offset-4"
    >
      github.com/rachts/MEDCHECK
    </a>
  );
}

/**
 * Shared editorial shell for legal document pages (Privacy and Terms).
 */
export function LegalPage({ title, intro, sections, lastUpdated }) {
  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);

  return (
    <div className="ed-app min-h-screen flex flex-col bg-[#f8f6f0] text-[#1a1a18]">
      <Navbar />

      <main className="pt-20 flex-1 flex flex-col">
        <article className="py-12 sm:py-16 px-4 sm:px-8 max-w-3xl mx-auto w-full text-left font-ibm-serif">
          <h1 className="font-newsreader text-[36px] sm:text-[44px] font-medium tracking-[-0.015em] text-[#1a1a18] mb-4 leading-[1.1]">
            {title}
          </h1>

          <p className="font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed pb-6 mb-8 border-b border-[#d5cfc0]">
            {intro}
          </p>

          <div className="space-y-8">
            {sections.map((section) => (
              <section key={section.heading}>
                <h2 className="font-newsreader text-[22px] font-semibold text-[#1a1a18] leading-tight mb-2.5">
                  {section.heading}
                </h2>
                <div className="space-y-3">
                  {section.paragraphs.map((paragraph, index) => (
                    <p
                      key={index}
                      className="font-ibm-serif text-[16px] text-[#2d2b26] leading-relaxed"
                    >
                      {paragraph}
                    </p>
                  ))}
                </div>
              </section>
            ))}
          </div>

          <p className="font-ibm-mono text-[11px] text-[#57534a] mt-10 pt-5 border-t border-[#d5cfc0]">
            {lastUpdated}
          </p>
        </article>
      </main>

      <Footer />
    </div>
  );
}
