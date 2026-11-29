(() => {
  const FPS = 30;
  const TOTAL_DURATION = 61.0;
  const TOTAL_FRAMES = Math.round(FPS * TOTAL_DURATION);

  const clamp01 = (v) => Math.max(0, Math.min(1, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const seg = (t, t0, t1) => clamp01((t - t0) / Math.max(0.0001, t1 - t0));

  const easeOutCubic = (x) => 1 - Math.pow(1 - clamp01(x), 3);
  const easeInOutCubic = (x) => {
    const t = clamp01(x);
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  };
  const easeOutExpo = (x) => {
    const t = clamp01(x);
    return t === 1 ? 1 : 1 - Math.pow(2, -10 * t);
  };
  const easeOutBack = (x) => {
    const t = clamp01(x);
    const c1 = 1.35;
    const c3 = c1 + 1;
    return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
  };

  const $ = (id) => document.getElementById(id);

  function fmtClock(tSec) {
    const s = Math.max(0, Math.floor(tSec));
    const mm = String(Math.floor(s / 60)).padStart(2, '0');
    const ss = String(s % 60).padStart(2, '0');
    return `${mm}:${ss}`;
  }

  function showScene(activeId) {
    const ids = [
      'scene-hook',
      'scene-checks',
      'scene-basket',
      'scene-catch',
      'scene-dayplan',
      'scene-india',
      'scene-close',
    ];
    for (const id of ids) {
      const el = $(id);
      if (el) el.style.display = id === activeId ? 'block' : 'none';
    }
  }

  function updateCaption(t) {
    const strip = $('caption-strip');
    const kicker = $('caption-kicker');
    const subtag = $('caption-subtag');
    const text = $('caption-text');

    if (t < 5.0 || t >= 57.6) {
      strip.style.opacity = '0';
      return;
    }

    const beats = [
      {
        t0: 5.0,
        t1: 8.2,
        kicker: '02 / WHAT IT CHECKS',
        sub: 'OPENFDA + CLINICAL RULES',
        crit: false,
        copy: 'MEDCHECK reads prescribing labels before you take medicines together.',
      },
      {
        t0: 8.2,
        t1: 13.0,
        kicker: '02 / WHAT IT CHECKS',
        sub: 'FOUR CORE SIGNALS',
        crit: false,
        copy: 'Four checks on every list, from interactions to stomach risk.',
      },
      {
        t0: 13.0,
        t1: 19.3,
        kicker: '03 / BUILD A BASKET',
        sub: 'COMMON INDIAN BRANDS',
        crit: false,
        copy: 'Start with Dolo 650, Ecosprin 75, Telma 40 and Glycomet 500.',
      },
      {
        t0: 19.3,
        t1: 25.0,
        kicker: '03 / INTERACTION MATRIX',
        sub: '6 PAIRS CHECKED',
        crit: false,
        copy: 'Six pairs checked. No clash yet, and Stomach Guardian reads 47 out of 100.',
      },
      {
        t0: 25.0,
        t1: 30.8,
        kicker: '04 / THE CATCH',
        sub: 'CRITICAL BLEEDING HAZARD',
        crit: true,
        copy: 'Add Warfarin. Ecosprin 75 plus Warfarin immediately flags CRITICAL.',
      },
      {
        t0: 30.8,
        t1: 38.0,
        kicker: '04 / STOMACH GUARDIAN',
        sub: 'SCORE: 78 / 100 HIGH',
        crit: true,
        copy: 'The score shows its workings: 48 average plus 30 synergy equals 78 out of 100.',
      },
      {
        t0: 38.0,
        t1: 46.0,
        kicker: '05 / THE DAY PLAN',
        sub: 'ANCHORED TO 07:00 AM',
        crit: false,
        copy: 'A full day plan: what to take, when, and with what food.',
      },
      {
        t0: 46.0,
        t1: 50.5,
        kicker: '06 / MADE FOR INDIA',
        sub: 'CDSCO SECTION 26A',
        crit: true,
        copy: 'Search a banned medicine like Phenacetin to see the official CDSCO Prohibited alert.',
      },
      {
        t0: 50.5,
        t1: 55.0,
        kicker: '06 / MADE FOR INDIA',
        sub: 'INDIAN CATALOGUE + DISCLAIMER',
        crit: false,
        copy: 'Ask about Ascoril LS Syrup for Indian catalogue info, substitutes and its disclaimer.',
      },
      {
        t0: 55.0,
        t1: 57.6,
        kicker: '07 / CLINICAL BRIEF',
        sub: 'EXPORT READY',
        crit: false,
        copy: 'Take the Doctor Report docket straight to your next clinic visit.',
      },
    ];

    const active = beats.find((b) => t >= b.t0 && t < b.t1);
    if (!active) {
      strip.style.opacity = '0';
      return;
    }

    const enter = easeOutCubic(seg(t, active.t0, active.t0 + 0.25));
    const exit = 1 - easeInOutCubic(seg(t, active.t1 - 0.16, active.t1));
    const op = Math.min(enter, exit);
    const ty = lerp(16, 0, enter);

    strip.style.opacity = String(op.toFixed(3));
    strip.style.transform = `translateY(${ty.toFixed(1)}px)`;
    strip.className = active.crit ? 'caption-strip caption-crit' : 'caption-strip';
    kicker.textContent = active.kicker;
    subtag.textContent = active.sub;
    text.textContent = active.copy;
  }

  function updateFolio(t) {
    const header = $('folio-header');
    const docket = $('folio-docket');
    const clock = $('folio-clock');
    const fill = $('folio-progress-fill');

    if (t < 5.0 || t >= 57.6) {
      header.style.opacity = '0';
      return;
    }

    const fade = Math.min(
      easeOutCubic(seg(t, 5.0, 5.35)),
      1 - easeInOutCubic(seg(t, 57.3, 57.6))
    );
    header.style.opacity = String(fade.toFixed(3));

    let label = '02 / WHAT IT CHECKS';
    if (t >= 13.0 && t < 25.0) label = '03 / SAFETY DASHBOARD';
    else if (t >= 25.0 && t < 38.0) label = '04 / THE CATCH & GUARDIAN';
    else if (t >= 38.0 && t < 46.0) label = '05 / 24-HOUR DAY PLAN';
    else if (t >= 46.0 && t < 55.0) label = '06 / MADE FOR INDIA';
    else if (t >= 55.0) label = '07 / CLINICAL BRIEF';

    docket.textContent = label;
    clock.textContent = fmtClock(t);
    fill.style.width = `${(clamp01(t / TOTAL_DURATION) * 100).toFixed(2)}%`;
  }

  function renderHook(t) {
    showScene('scene-hook');
    const card = $('hook-card');
    const rule = $('hook-rule');
    const line1 = $('hook-line-1');
    const line2 = $('hook-line-2');
    const stamp = $('hook-stamp');

    const pRule = easeOutExpo(seg(t, 0.25, 0.95));
    rule.style.width = `${(pRule * 100).toFixed(1)}%`;

    const pL1 = easeOutCubic(seg(t, 0.85, 1.45));
    const pL2 = easeOutCubic(seg(t, 1.15, 1.80));
    line1.style.transform = `translateY(${lerp(110, 0, pL1).toFixed(1)}%)`;
    line2.style.transform = `translateY(${lerp(110, 0, pL2).toFixed(1)}%)`;

    // Stamp slam at t = 2.60s
    const pStamp = seg(t, 2.55, 2.82);
    if (pStamp <= 0) {
      stamp.style.opacity = '0';
      stamp.style.transform = 'translateZ(600px) scale(2.3) rotate(-8deg)';
    } else if (pStamp < 1) {
      const k = easeOutExpo(pStamp);
      stamp.style.opacity = String(Math.min(1, pStamp * 3).toFixed(3));
      stamp.style.transform = `translateZ(${lerp(600, 0, k).toFixed(1)}px) scale(${lerp(2.3, 1, k).toFixed(3)}) rotate(${lerp(-8, -2.5, k).toFixed(2)}deg)`;
    } else {
      // Micro settle bounce right after 2.82s
      const settle = seg(t, 2.82, 3.05);
      const bump = Math.sin(settle * Math.PI) * 0.03 * (1 - settle);
      stamp.style.opacity = '1';
      stamp.style.transform = `translateZ(0px) scale(${(1 + bump).toFixed(3)}) rotate(-2.5deg)`;
    }

    // Tactile camera jolt right at stamp impact (2.78s - 2.98s)
    let joltX = 0;
    let joltY = 0;
    if (t >= 2.74 && t <= 2.98) {
      const jp = (t - 2.74) / 0.24;
      const damp = 1 - jp;
      joltX = Math.sin(jp * Math.PI * 5) * 6 * damp;
      joltY = Math.cos(jp * Math.PI * 4) * 8 * damp;
    }

    // Hinge page turn exit at 4.55s - 5.0s
    const pTurn = easeInOutCubic(seg(t, 4.55, 5.0));
    const rotY = lerp(0, -92, pTurn);
    card.style.opacity = String((1 - seg(t, 4.88, 5.0)).toFixed(3));
    card.style.transform = `translate3d(${joltX.toFixed(1)}px, ${joltY.toFixed(1)}px, 0) rotateY(${rotY.toFixed(2)}deg)`;
  }

  function renderChecks(t) {
    showScene('scene-checks');
    const landingWrap = $('checks-landing-wrap');
    const imgLanding = $('img-landing');
    const ledgerWrap = $('checks-ledger-wrap');

    const pEnter = easeOutCubic(seg(t, 5.0, 5.8));
    const pRecede = easeInOutCubic(seg(t, 8.0, 8.8));
    const pExit = easeInOutCubic(seg(t, 12.6, 13.0));

    // Landing page enters in 3D perspective, pans slightly to show "What the checker reads"
    const panLanding = easeInOutCubic(seg(t, 5.4, 8.2));
    imgLanding.style.transform = `translateY(${lerp(0, -250, panLanding).toFixed(1)}px)`;

    const lRotY = lerp(-15, 3, pEnter) + lerp(0, -10, pRecede);
    const lRotX = lerp(9, 2, pEnter) + lerp(0, 8, pRecede);
    const lZ = lerp(-240, 0, pEnter) + lerp(0, -220, pRecede);
    const lY = lerp(90, 0, pEnter) + lerp(0, -140, pRecede);
    const lOp = pEnter * lerp(1, 0.25, pRecede) * (1 - pExit);

    landingWrap.style.opacity = String(lOp.toFixed(3));
    landingWrap.style.transform = `translate3d(0, ${lY.toFixed(1)}px, ${lZ.toFixed(1)}px) rotateX(${lRotX.toFixed(2)}deg) rotateY(${lRotY.toFixed(2)}deg)`;

    // Four ledger lines ruled in one by one (8.2s - 13.0s)
    const pLedger = easeOutCubic(seg(t, 8.1, 8.75));
    const ledgerRotX = lerp(12, 0, pLedger) + lerp(0, -8, pExit);
    const ledgerRotY = lerp(10, 0, pLedger) + lerp(0, -18, pExit);
    const ledgerZ = lerp(-180, 30, pLedger) + lerp(0, -180, pExit);
    const ledgerX = lerp(0, -140, pExit);
    ledgerWrap.style.opacity = String((pLedger * (1 - pExit)).toFixed(3));
    ledgerWrap.style.transform = `translate3d(${ledgerX.toFixed(1)}px, ${lerp(120, 0, pLedger).toFixed(1)}px, ${ledgerZ.toFixed(1)}px) rotateX(${ledgerRotX.toFixed(2)}deg) rotateY(${ledgerRotY.toFixed(2)}deg)`;

    const rowTimes = [8.7, 9.6, 10.5, 11.4];
    rowTimes.forEach((rt, idx) => {
      const row = $(`chk-row-${idx}`);
      const rule = $(`chk-rule-${idx}`);
      const pRow = easeOutCubic(seg(t, rt, rt + 0.45));
      const pRule = easeOutExpo(seg(t, rt + 0.1, rt + 0.65));
      row.style.opacity = String(pRow.toFixed(3));
      row.style.transform = `translateX(${lerp(-28, 0, pRow).toFixed(1)}px)`;
      rule.style.width = `${(pRule * 100).toFixed(1)}%`;
    });
  }

  function renderBasket(t) {
    showScene('scene-basket');
    const buildStage = $('basket-build-stage');
    const resultsStage = $('basket-results-stage');
    const emptyHint = $('slot-empty-hint');
    const countBadge = $('basket-count-badge');
    const searchTyped = $('basket-search-typed');
    const addPill = $('basket-add-pill');
    const analyzeBtn = $('basket-analyze-btn');

    const chipNames = ['Dolo 650', 'Ecosprin 75', 'Telma 40', 'Glycomet 500'];
    const chipTimes = [13.45, 14.6, 15.75, 16.9];

    // Phase 3A: 13.0s - 19.3s
    const pBuildIn = easeOutCubic(seg(t, 13.0, 13.5));
    const pSwap = easeInOutCubic(seg(t, 18.85, 19.45));
    const buildOp = pBuildIn * (1 - pSwap);

    buildStage.style.opacity = String(buildOp.toFixed(3));
    const bRotY = lerp(12, -2, pBuildIn) + lerp(0, -18, pSwap);
    const bRotX = lerp(6, 1.5, pBuildIn);
    const bX = lerp(80, 0, pBuildIn) + lerp(0, -240, pSwap);
    const bZ = lerp(-120, 0, pBuildIn) + lerp(0, -180, pSwap);
    buildStage.style.transform = `translate3d(${bX.toFixed(1)}px, 0, ${bZ.toFixed(1)}px) rotateX(${bRotX.toFixed(2)}deg) rotateY(${bRotY.toFixed(2)}deg)`;

    let activeCount = 0;
    let typedDisplay = 'Search brand or generic name...';
    let addHighlight = false;

    chipTimes.forEach((ct, idx) => {
      const chipEl = $(`fly-chip-${idx}`);
      // Brief typing preview 0.35s before fly-in
      if (t >= ct - 0.35 && t < ct + 0.25) {
        const typeFrac = clamp01((t - (ct - 0.35)) / 0.25);
        const chars = Math.max(1, Math.ceil(chipNames[idx].length * typeFrac));
        typedDisplay = chipNames[idx].slice(0, chars);
        if (t >= ct - 0.08) addHighlight = true;
      }

      const pFly = seg(t, ct, ct + 0.55);
      if (pFly <= 0) {
        chipEl.style.opacity = '0';
        chipEl.style.transform = 'translate3d(420px, -120px, 260px) rotateY(-24deg) rotateZ(5deg)';
      } else {
        activeCount = idx + 1;
        const k = easeOutBack(pFly);
        const op = clamp01(pFly * 4);
        const x = lerp(420, 0, k);
        const y = lerp(-90, 0, k);
        const z = lerp(260, 0, easeOutCubic(pFly));
        const ry = lerp(-24, 0, easeOutCubic(pFly));
        const rz = lerp(5, 0, easeOutCubic(pFly));
        chipEl.style.opacity = String(op.toFixed(3));
        chipEl.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, ${z.toFixed(1)}px) rotateY(${ry.toFixed(2)}deg) rotateZ(${rz.toFixed(2)}deg)`;
      }
    });

    emptyHint.style.opacity = activeCount === 0 ? '1' : '0';
    countBadge.textContent = `${activeCount} MEDICINE${activeCount === 1 ? '' : 'S'}`;
    searchTyped.textContent = typedDisplay;
    addPill.style.backgroundColor = addHighlight ? '#8b2500' : '#1a1a18';

    // Button press impulse at 18.35s - 18.85s
    const pPress = seg(t, 18.35, 18.85);
    if (pPress > 0 && pPress < 1) {
      const pulse = Math.sin(pPress * Math.PI);
      analyzeBtn.style.backgroundColor = '#8b2500';
      analyzeBtn.style.borderColor = '#8b2500';
      analyzeBtn.style.transform = `scale(${(1 - 0.025 * pulse).toFixed(3)})`;
    } else {
      analyzeBtn.style.backgroundColor = '#1a1a18';
      analyzeBtn.style.borderColor = '#1a1a18';
      analyzeBtn.style.transform = 'scale(1)';
    }

    // Phase 3B: 19.3s - 25.0s (4-drug results header + Network Web + 47/100 strip)
    const pResIn = easeOutCubic(seg(t, 19.25, 19.9));
    const pResOut = easeInOutCubic(seg(t, 24.65, 25.0));
    resultsStage.style.opacity = String((pResIn * (1 - pResOut)).toFixed(3));
    resultsStage.style.transform = `translate3d(${lerp(180, 0, pResIn).toFixed(1)}px, 0, ${lerp(-140, 0, pResIn).toFixed(1)}px)`;

    const sumPlate = $('res4-summary-plate');
    const netPlate = $('res4-network-plate');
    const guardStrip = $('res4-guardian-strip');

    const pSum = easeOutCubic(seg(t, 19.3, 19.85));
    const pNet = easeOutCubic(seg(t, 19.55, 20.2));
    const pG = easeOutCubic(seg(t, 19.95, 20.5));
    const drift = Math.sin(clamp01(seg(t, 20.2, 24.6)) * Math.PI) * 3.2;

    sumPlate.style.opacity = String(pSum.toFixed(3));
    sumPlate.style.transform = `translate3d(0, ${lerp(30, 0, pSum).toFixed(1)}px, 30px)`;

    netPlate.style.opacity = String(pNet.toFixed(3));
    netPlate.style.transform = `translate3d(0, ${lerp(40, 0, pNet).toFixed(1)}px, 0) rotateX(${(2.5 - drift * 0.4).toFixed(2)}deg) rotateY(${(-4.0 + drift).toFixed(2)}deg)`;

    guardStrip.style.opacity = String(pG.toFixed(3));
    guardStrip.style.transform = `translate3d(0, ${lerp(35, 0, pG).toFixed(1)}px, 45px)`;
  }

  function renderCatch(t) {
    showScene('scene-catch');
    const pairStage = $('catch-pair-stage');
    const guardianStage = $('guardian-modal-stage');

    const pSwitch = easeInOutCubic(seg(t, 30.55, 31.15));
    const pExitAll = easeInOutCubic(seg(t, 37.6, 38.0));

    // Phase 4A: 25.0s - 30.8s
    const pairOp = (1 - pSwitch);
    pairStage.style.opacity = String(pairOp.toFixed(3));
    pairStage.style.transform = `translate3d(${lerp(0, -160, pSwitch).toFixed(1)}px, 0, ${lerp(0, -220, pSwitch).toFixed(1)}px) rotateY(${lerp(0, -14, pSwitch).toFixed(2)}deg)`;

    const warfDrop = $('warfarin-drop-plate');
    const sum5 = $('res5-summary-plate');
    const net5 = $('res5-network-plate');
    const crit5 = $('res5-critical-plate');

    const pWarf = easeOutBack(seg(t, 25.0, 25.55));
    warfDrop.style.opacity = String(clamp01(seg(t, 25.0, 25.25)).toFixed(3));
    warfDrop.style.transform = `translate3d(${lerp(-180, 0, pWarf).toFixed(1)}px, ${lerp(-40, 0, pWarf).toFixed(1)}px, ${lerp(240, 40, easeOutCubic(seg(t, 25.0, 25.55))).toFixed(1)}px) rotateZ(${lerp(-4, 0, pWarf).toFixed(2)}deg)`;

    const pAlerts = easeOutCubic(seg(t, 25.95, 26.55));
    const pCrit = easeOutBack(seg(t, 26.25, 26.95));

    sum5.style.opacity = String(pAlerts.toFixed(3));
    sum5.style.transform = `translate3d(0, ${lerp(24, 0, pAlerts).toFixed(1)}px, 15px)`;

    net5.style.opacity = String(pAlerts.toFixed(3));
    net5.style.transform = `translate3d(0, ${lerp(28, 0, pAlerts).toFixed(1)}px, -25px) rotateX(2deg) rotateY(3.5deg)`;

    const critDrift = Math.sin(seg(t, 27.0, 30.5) * Math.PI) * 2.5;
    crit5.style.opacity = String(clamp01(seg(t, 26.25, 26.55)).toFixed(3));
    crit5.style.transform = `translate3d(0, ${lerp(55, 0, pCrit).toFixed(1)}px, ${lerp(0, 60, pCrit).toFixed(1)}px) rotateY(${(-3 + critDrift).toFixed(2)}deg)`;

    // Phase 4B: 30.8s - 38.0s (Stomach Guardian Score Breakdown)
    const pGIn = easeOutCubic(seg(t, 30.7, 31.35));
    const gOp = pGIn * (1 - pExitAll);
    guardianStage.style.opacity = String(gOp.toFixed(3));

    const gRotX = lerp(9, 0, pGIn) + lerp(0, 5, pExitAll);
    const gRotY = lerp(8, 0, pGIn) + lerp(0, -14, pExitAll);
    const gZ = lerp(-150, 0, pGIn) + lerp(0, -140, pExitAll);
    guardianStage.style.transform = `translate3d(0, ${lerp(80, 0, pGIn).toFixed(1)}px, ${gZ.toFixed(1)}px) rotateX(${gRotX.toFixed(2)}deg) rotateY(${gRotY.toFixed(2)}deg)`;

    // Pan Stomach Guardian down cleanly from score hero (-205px) into full workings ledger (-495px)
    const panSG = easeInOutCubic(seg(t, 31.8, 36.2));
    const sgImg = $('img-guardian');
    sgImg.style.transform = `translateY(${lerp(-205, -495, panSG).toFixed(1)}px)`;

    const mathCallout = $('guardian-math-callout');
    const pMath = easeOutCubic(seg(t, 33.4, 34.0));
    mathCallout.style.opacity = String(pMath.toFixed(3));
    mathCallout.style.transform = `translate3d(0, ${lerp(24, 0, pMath).toFixed(1)}px, 40px)`;
  }

  function renderDayPlan(t) {
    showScene('scene-dayplan');
    const tlWrap = $('dayplan-timeline-wrap');
    const foodWrap = $('dayplan-food-wrap');
    const sweepBar = $('timeline-sweep-bar');

    const pIn = easeOutCubic(seg(t, 38.0, 38.65));
    const pOut = easeInOutCubic(seg(t, 45.6, 46.0));
    const drift = Math.sin(seg(t, 38.7, 45.5) * Math.PI) * 3.0;

    tlWrap.style.opacity = String((pIn * (1 - pOut)).toFixed(3));
    tlWrap.style.transform = `translate3d(${lerp(90, 0, pIn) + lerp(0, -140, pOut)}px, 0, ${lerp(-120, 20, pIn).toFixed(1)}px) rotateX(${lerp(6, 1.5, pIn).toFixed(2)}deg) rotateY(${(lerp(10, -2, pIn) + drift).toFixed(2)}deg)`;

    const pFood = easeOutCubic(seg(t, 39.1, 39.8));
    foodWrap.style.opacity = String((pFood * (1 - pOut)).toFixed(3));
    foodWrap.style.transform = `translate3d(${lerp(-60, 0, pFood).toFixed(1)}px, ${lerp(40, 0, pFood).toFixed(1)}px, ${lerp(-80, 45, pFood).toFixed(1)}px) rotateY(${(-5 + drift * 0.6).toFixed(2)}deg)`;

    // Sweep indicator across 8:00 AM -> 1:00 PM -> 7:00 PM -> 10:00 PM slots
    const slotsY = [156, 305, 458, 616];
    const pSweep = seg(t, 39.0, 45.2);
    if (pSweep > 0 && pSweep < 1) {
      const idx = Math.min(3, Math.floor(pSweep * 4));
      const local = (pSweep * 4) - idx;
      const curY = idx < 3 ? lerp(slotsY[idx], slotsY[idx + 1], easeInOutCubic(clamp01((local - 0.65) / 0.35))) : slotsY[3];
      sweepBar.style.opacity = String((1 - pOut).toFixed(3));
      sweepBar.style.top = `${curY.toFixed(1)}px`;
    } else {
      sweepBar.style.opacity = '0';
    }
  }

  function renderIndia(t) {
    showScene('scene-india');
    const banStage = $('india-ban-stage');
    const catStage = $('india-cat-stage');
    const stamp = $('cdsco-status-stamp');
    const imgAscoril = $('img-ascoril');

    // Beat 6A: 46.0s - 50.5s (Phenacetin CDSCO ban alert)
    const pBanIn = easeOutCubic(seg(t, 46.0, 46.55));
    const pPageTurn = easeInOutCubic(seg(t, 50.25, 50.75));
    const banOp = pBanIn * (1 - pPageTurn);

    banStage.style.opacity = String(banOp.toFixed(3));
    banStage.style.transform = `translate3d(${lerp(0, -180, pPageTurn).toFixed(1)}px, ${lerp(50, 0, pBanIn).toFixed(1)}px, ${lerp(-100, 10, pBanIn).toFixed(1)}px) rotateY(${lerp(10, -2, pBanIn) + lerp(0, -28, pPageTurn)}deg)`;

    const pStamp = easeOutBack(seg(t, 46.6, 47.05));
    stamp.style.opacity = String(clamp01(seg(t, 46.6, 46.85)).toFixed(3));
    stamp.style.transform = `scale(${lerp(1.12, 1, pStamp).toFixed(3)}) translateZ(35px)`;

    // Beat 6B: 50.5s - 55.0s (Ascoril LS Syrup catalogue)
    const pCatIn = easeOutCubic(seg(t, 50.45, 51.05));
    const pCatOut = easeInOutCubic(seg(t, 54.65, 55.0));
    catStage.style.opacity = String((pCatIn * (1 - pCatOut)).toFixed(3));
    catStage.style.transform = `translate3d(${lerp(180, 0, pCatIn) + lerp(0, -140, pCatOut)}px, 0, ${lerp(-140, 15, pCatIn).toFixed(1)}px) rotateY(${lerp(18, -2, pCatIn) + lerp(0, -14, pCatOut)}deg)`;

    const panAsc = easeInOutCubic(seg(t, 51.3, 54.4));
    imgAscoril.style.transform = `translateY(${lerp(0, -66, panAsc).toFixed(1)}px)`;
  }

  function renderClose(t) {
    showScene('scene-close');
    const reportStage = $('close-report-stage');
    const endCard = $('close-endcard');
    const imgReport = $('img-report');

    // 55.0s - 57.6s: Doctor Report docket
    const pRepIn = easeOutCubic(seg(t, 55.0, 55.5));
    const pEndIn = easeInOutCubic(seg(t, 57.5, 58.05));

    reportStage.style.opacity = String((pRepIn * (1 - pEndIn)).toFixed(3));
    reportStage.style.transform = `translate3d(0, ${lerp(60, 0, pRepIn).toFixed(1)}px, ${lerp(-100, 15, pRepIn).toFixed(1)}px) rotateX(${lerp(6, 1, pRepIn).toFixed(2)}deg) rotateY(${lerp(-8, 2, pRepIn).toFixed(2)}deg)`;

    const panRep = easeInOutCubic(seg(t, 55.3, 57.5));
    imgReport.style.transform = `translateY(${lerp(0, -35, panRep).toFixed(1)}px)`;

    // 57.6s - 61.0s: Ink End Card
    endCard.style.opacity = String(pEndIn.toFixed(3));
    endCard.style.transform = `translate3d(0, ${lerp(40, 0, pEndIn).toFixed(1)}px, 0) scale(${lerp(1.03, 1, pEndIn).toFixed(3)})`;
  }

  window.__REEL_META = { fps: FPS, totalDuration: TOTAL_DURATION, totalFrames: TOTAL_FRAMES };

  window.__renderFrame = function (frameIndex) {
    const t = Math.max(0, Math.min(TOTAL_DURATION, frameIndex / FPS));
    updateFolio(t);
    updateCaption(t);

    if (t < 5.0) renderHook(t);
    else if (t < 13.0) renderChecks(t);
    else if (t < 25.0) renderBasket(t);
    else if (t < 38.0) renderCatch(t);
    else if (t < 46.0) renderDayPlan(t);
    else if (t < 55.0) renderIndia(t);
    else renderClose(t);
  };
})();
