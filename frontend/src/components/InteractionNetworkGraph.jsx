import React, { useMemo } from 'react';
import { useMedicine } from '../context/MedicineContext';
import { NetworkIcon } from '../pages/landing-icons';

const SEVERITY_STYLES = {
  high: {
    label: 'HIGH',
    strokeColor: '#8b2500',
    strokeWidth: 2.5,
    strokeDash: undefined,
    bg: '#f3e9e4',
  },
  moderate: {
    label: 'MODERATE',
    strokeColor: '#8a5300',
    strokeWidth: 2,
    strokeDash: '6 4',
    bg: '#f4eee0',
  },
  low: {
    label: 'LOW',
    strokeColor: '#2d4a22',
    strokeWidth: 2,
    strokeDash: '2 4',
    bg: '#e8eee3',
  },
  safe: {
    label: 'SAFE',
    strokeColor: '#2d4a22',
    strokeWidth: 1.75,
    strokeDash: '2 4',
    bg: '#e8eee3',
  },
};

function InteractionNetworkGraphBase() {
  const { medicines, results, resultsStale, selectMedicine, selectedMedicineName } = useMedicine();

  // Compute node coordinates and compact SVG dimensions sized to node count
  const { nodePositions, svgWidth, svgHeight, centerX, centerY } = useMemo(() => {
    const count = medicines.length;
    const width = 620;

    if (count === 0) {
      return { nodePositions: {}, svgWidth: width, svgHeight: 132, centerX: width / 2, centerY: 66 };
    }

    if (count === 2) {
      const height = 132;
      const cy = 52;
      const positions = {};
      [155, 465].forEach((x, idx) => {
        const med = medicines[idx];
        positions[med.name.toLowerCase()] = {
          x,
          y: cy,
          med,
          labelX: 0,
          labelY: 32,
          textAnchor: 'middle',
        };
      });
      return { nodePositions: positions, svgWidth: width, svgHeight: height, centerX: width / 2, centerY: cy };
    }

    if (count === 3) {
      const height = 236;
      const coords = [
        { x: width / 2, y: 62, labelX: 0, labelY: -24, textAnchor: 'middle' },
        { x: 465, y: 174, labelX: 0, labelY: 32, textAnchor: 'middle' },
        { x: 155, y: 174, labelX: 0, labelY: 32, textAnchor: 'middle' },
      ];
      const positions = {};
      medicines.forEach((med, index) => {
        positions[med.name.toLowerCase()] = {
          ...coords[index],
          med,
        };
      });
      return { nodePositions: positions, svgWidth: width, svgHeight: height, centerX: width / 2, centerY: 130 };
    }

    const height = 300;
    const cx = width / 2;
    const cy = height / 2;
    const radiusX = 160;
    const radiusY = 92;

    const positions = {};
    medicines.forEach((med, index) => {
      const angle = (index / count) * 2 * Math.PI - Math.PI / 2;
      const x = cx + radiusX * Math.cos(angle);
      const y = cy + radiusY * Math.sin(angle);
      const dy = y - cy;
      const dx = x - cx;

      let labelX = 0;
      let labelY = 32;
      let textAnchor = 'middle';

      if (dy < -28) {
        labelY = -24;
      } else if (dy > 28) {
        labelY = 32;
      } else {
        labelX = dx < 0 ? -24 : 24;
        labelY = 4;
        textAnchor = dx < 0 ? 'end' : 'start';
      }

      positions[med.name.toLowerCase()] = {
        x,
        y,
        med,
        labelX,
        labelY,
        textAnchor,
      };
    });
    return { nodePositions: positions, svgWidth: width, svgHeight: height, centerX: cx, centerY: cy };
  }, [medicines]);

  // Lookup helper supporting both exact basket name and resolved generic name
  const findNodePosition = useMemo(() => {
    const aliasMap = new Map();
    Object.entries(nodePositions).forEach(([key, pos]) => {
      aliasMap.set(key, pos);
      const profileGeneric = results?.profiles?.[key]?.generic_name?.toLowerCase();
      if (profileGeneric && !aliasMap.has(profileGeneric)) {
        aliasMap.set(profileGeneric, pos);
      }
    });
    return (drugName) => aliasMap.get((drugName || '').toLowerCase());
  }, [nodePositions, results]);

  // Compute link paths and non-overlapping severity labels between interacting pairs
  const links = useMemo(() => {
    const activeResults = results && !resultsStale ? results : null;
    if (!activeResults) return [];

    const rawInteractions = (activeResults.interactions || []).filter(
      (ix) => ix && ix.severity && ix.severity !== 'none'
    );

    const mapped = rawInteractions
      .map((interaction, idx) => {
        const posA = findNodePosition(interaction.drug_a);
        const posB = findNodePosition(interaction.drug_b);
        if (!posA || !posB || posA === posB) return null;

        const style = SEVERITY_STYLES[interaction.severity] || SEVERITY_STYLES.low;
        return {
          id: `link-${idx}`,
          posA,
          posB,
          severity: interaction.severity,
          ...style,
        };
      })
      .filter(Boolean);

    // When 2 verified medicines are analyzed as safe with zero interactions, show a visible SAFE link
    if (mapped.length === 0 && medicines.length === 2 && activeResults.safe) {
      const posA = nodePositions[medicines[0].name.toLowerCase()];
      const posB = nodePositions[medicines[1].name.toLowerCase()];
      if (posA && posB) {
        mapped.push({
          id: 'link-safe-pair',
          posA,
          posB,
          severity: 'safe',
          ...SEVERITY_STYLES.safe,
        });
      }
    }

    return mapped.map((link, idx) => {
      const mx = (link.posA.x + link.posB.x) / 2;
      const my = (link.posA.y + link.posB.y) / 2;
      const crossesCenter =
        mapped.length > 3 && Math.hypot(mx - centerX, my - centerY) < 20;
      const t = crossesCenter ? (idx % 2 === 0 ? 0.36 : 0.64) : 0.5;
      const labelX = link.posA.x + (link.posB.x - link.posA.x) * t;
      const labelY = link.posA.y + (link.posB.y - link.posA.y) * t;
      const pillWidth = Math.max(46, link.label.length * 7.2 + 14);

      return {
        ...link,
        labelX,
        labelY,
        pillWidth,
      };
    });
  }, [results, resultsStale, findNodePosition, medicines, nodePositions, centerX, centerY]);

  if (medicines.length < 2) {
    return null;
  }

  return (
    <div className="ed-sheet p-5 flex flex-col items-center">
      {/* Header bar */}
      <div className="w-full flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 pb-3 mb-3 border-b border-[#d5cfc0]">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 border border-[#1a1a18] bg-[#f8f6f0] text-[#1a1a18] flex items-center justify-center shrink-0">
            <NetworkIcon size={15} />
          </div>
          <div>
            <h3 className="font-newsreader text-[18px] font-semibold text-[#1a1a18] leading-tight">
              Interaction Network Web
            </h3>
            <p className="font-ibm-mono text-[11px] text-[#57534a] mt-0.5">
              Interaction map · Click any node to open profile
            </p>
          </div>
        </div>

        {/* Severity Legend with matching line samples */}
        <div className="flex flex-wrap items-center gap-2" aria-label="Interaction line severity legend">
          <span className="ed-tag ed-tag-crit">
            <svg width="22" height="8" aria-hidden="true">
              <line x1="0" y1="4" x2="22" y2="4" stroke="#8b2500" strokeWidth="2.5" strokeLinecap="square" />
            </svg>
            <span>High</span>
          </span>
          <span className="ed-tag ed-tag-caut">
            <svg width="22" height="8" aria-hidden="true">
              <line x1="0" y1="4" x2="22" y2="4" stroke="#8a5300" strokeWidth="2" strokeDasharray="6 4" strokeLinecap="square" />
            </svg>
            <span>Moderate</span>
          </span>
          <span className="ed-tag ed-tag-safe">
            <svg width="22" height="8" aria-hidden="true">
              <line x1="0" y1="4" x2="22" y2="4" stroke="#2d4a22" strokeWidth="2" strokeDasharray="2 4" strokeLinecap="square" />
            </svg>
            <span>Low</span>
          </span>
        </div>
      </div>

      {/* Square Flat SVG Canvas sized cleanly to content */}
      <div className="w-full relative bg-[#f8f6f0] border border-[#d5cfc0]">
        <svg
          className="w-full h-auto block"
          viewBox={`0 0 ${svgWidth} ${svgHeight}`}
          role="img"
          aria-label="Medicine interaction map"
        >
          {/* Connecting Interaction Links */}
          {links.map((link) => (
            <line
              key={link.id}
              x1={link.posA.x}
              y1={link.posA.y}
              x2={link.posB.x}
              y2={link.posB.y}
              stroke={link.strokeColor}
              strokeWidth={link.strokeWidth}
              strokeDasharray={link.strokeDash}
              strokeLinecap="square"
            />
          ))}

          {/* Edge Severity Labels */}
          {links.map((link) => (
            <g key={`${link.id}-badge`} transform={`translate(${link.labelX}, ${link.labelY})`}>
              <rect
                x={-link.pillWidth / 2}
                y={-10}
                width={link.pillWidth}
                height={20}
                fill={link.bg}
                stroke={link.strokeColor}
                strokeWidth={1}
              />
              <text
                y={3.5}
                textAnchor="middle"
                style={{ fontFamily: "'IBM Plex Mono', monospace", fontSize: '11px', letterSpacing: '0.06em' }}
                fill={link.strokeColor}
                fontWeight="600"
              >
                {link.label}
              </text>
            </g>
          ))}

          {/* Medicine Nodes (Square Architectural Frames) */}
          {Object.entries(nodePositions).map(([key, node]) => {
            const isSelected = selectedMedicineName?.toLowerCase() === key;
            const hasCritical = links.some(
              (l) =>
                (l.posA.med.name.toLowerCase() === key || l.posB.med.name.toLowerCase() === key) &&
                l.severity === 'high'
            );

            let nodeFill = '#f8f6f0';
            let nodeStroke = '#1a1a18';
            let iconColor = '#1a1a18';

            if (isSelected) {
              nodeFill = '#1a1a18';
              nodeStroke = '#1a1a18';
              iconColor = '#f8f6f0';
            } else if (hasCritical) {
              nodeFill = '#f3e9e4';
              nodeStroke = '#8b2500';
              iconColor = '#8b2500';
            }

            return (
              <g
                key={key}
                transform={`translate(${node.x}, ${node.y})`}
                onClick={() => selectMedicine(node.med.name)}
                className={`cursor-pointer ed-graph-node ${isSelected ? 'selected' : ''}`}
                role="button"
                tabIndex={0}
                aria-label={`View profile for ${node.med.name}`}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    selectMedicine(node.med.name);
                  }
                }}
              >
                {/* Sharp Rectangular Node Frame */}
                <rect
                  className="ed-node-frame"
                  x={-16}
                  y={-16}
                  width={32}
                  height={32}
                  fill={nodeFill}
                  stroke={nodeStroke}
                  strokeWidth={isSelected ? 2 : 1.5}
                />

                {/* Geometric Angular Pill Mark */}
                <g
                  fill="none"
                  stroke={iconColor}
                  strokeWidth={1.4}
                  strokeLinecap="square"
                  strokeLinejoin="miter"
                  aria-hidden="true"
                >
                  <polygon points="3,-7 7,-3 -3,7 -7,3" />
                  <line x1={-2} y1={-2} x2={2} y2={2} />
                </g>

                {/* Medicine Name Label positioned radially outside edges */}
                <text
                  x={node.labelX}
                  y={node.labelY}
                  textAnchor={node.textAnchor}
                  style={{ fontFamily: "'IBM Plex Mono', monospace", fontSize: '12px', letterSpacing: '0.03em' }}
                  fill={hasCritical && !isSelected ? '#8b2500' : '#1a1a18'}
                  fontWeight={isSelected || hasCritical ? '600' : '500'}
                >
                  {node.med.name}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

export const InteractionNetworkGraph = React.memo(InteractionNetworkGraphBase);
export default InteractionNetworkGraph;
