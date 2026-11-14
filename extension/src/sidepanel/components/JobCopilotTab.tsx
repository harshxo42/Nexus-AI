import React, { useState } from 'react';
import { Briefcase, CheckCircle2, AlertCircle, Sparkles, Award } from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';

export const JobCopilotTab: React.FC = () => {
  const { pageContext } = useNexusStore();
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [matchResult, setMatchResult] = useState<{
    roleTitle: string;
    company: string;
    matchScore: number;
    matchingSkills: string[];
    missingSkills: string[];
    tailoredBullets: string[];
  } | null>({
    roleTitle: 'Software Engineer II / AI Platforms',
    company: 'TechCorp Labs',
    matchScore: 84,
    matchingSkills: ['TypeScript', 'React', 'FastAPI', 'PostgreSQL', 'LangGraph', 'Docker', 'Chrome Extensions'],
    missingSkills: ['Kubernetes Operators', 'gRPC Microservices', 'OpenTelemetry Tracing'],
    tailoredBullets: [
      'Architected Chrome MV3 Agentic Copilot with strict typed IPC messaging and Human-in-the-Loop approval gates.',
      'Designed hybrid semantic retrieval pipeline combining pgvector embeddings with FastAPI streaming endpoints.',
    ],
  });

  const handleAnalyzePage = () => {
    setIsAnalyzing(true);
    setTimeout(() => {
      setIsAnalyzing(false);
      setMatchResult({
        roleTitle: pageContext?.title.slice(0, 35) || 'Full Stack AI Engineer',
        company: pageContext?.domain || 'Target Company',
        matchScore: 88,
        matchingSkills: ['TypeScript', 'FastAPI', 'Python', 'Agentic Workflows', 'Tailwind CSS', 'Vite'],
        missingSkills: ['Terraform', 'Kafka Streaming', 'CI/CD Matrix'],
        tailoredBullets: [
          'Implemented end-to-end autonomous browser action engine with DOM mutation verification and zero RCE policy.',
          'Built high-performance state synchronization across MV3 service workers and React side panels.',
        ],
      });
    }, 800);
  };

  return (
    <div className="flex flex-col h-[calc(100vh-140px)] overflow-y-auto px-4 py-3 space-y-4">
      {/* Job Copilot Header */}
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
            <Briefcase size={14} className="text-blue-500" />
            <span>Job Copilot & ATS Matcher</span>
          </span>
          <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 font-semibold">
            Resume Loaded
          </span>
        </div>

        <p className="text-[11px] text-gray-600 dark:text-gray-400">
          Extract requirements from this job post and benchmark against your resume profile for ATS scoring and skill-gap analysis.
        </p>

        <button
          onClick={handleAnalyzePage}
          disabled={isAnalyzing}
          className="w-full py-2 px-3 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors disabled:opacity-50"
        >
          <Sparkles size={14} />
          <span>{isAnalyzing ? 'Parsing JD & Calculating ATS Score...' : 'Analyze Current Job Page'}</span>
        </button>
      </div>

      {/* Match Result Display */}
      {matchResult && (
        <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-3">
          <div className="flex items-center justify-between border-b border-gray-100 dark:border-gray-800 pb-2">
            <div>
              <h3 className="text-xs font-bold text-gray-900 dark:text-white truncate max-w-[200px]">
                {matchResult.roleTitle}
              </h3>
              <p className="text-[11px] text-gray-500 dark:text-gray-400">{matchResult.company}</p>
            </div>

            <div className="flex items-center space-x-1 px-2.5 py-1 rounded-xl bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-900/50">
              <Award size={15} className="text-blue-600 dark:text-blue-400" />
              <span className="font-extrabold text-xs text-blue-700 dark:text-blue-300">
                {matchResult.matchScore}%
              </span>
            </div>
          </div>

          {/* Matched Skills */}
          <div className="space-y-1.5">
            <span className="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400 flex items-center space-x-1">
              <CheckCircle2 size={12} />
              <span>Matched Skills ({matchResult.matchingSkills.length})</span>
            </span>
            <div className="flex flex-wrap gap-1">
              {matchResult.matchingSkills.map((skill) => (
                <span
                  key={skill}
                  className="text-[10px] px-2 py-0.5 rounded-md bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-900/50"
                >
                  {skill}
                </span>
              ))}
            </div>
          </div>

          {/* Missing Skills / Gaps */}
          <div className="space-y-1.5">
            <span className="text-[11px] font-semibold text-amber-600 dark:text-amber-400 flex items-center space-x-1">
              <AlertCircle size={12} />
              <span>Missing Keywords / Skill Gaps ({matchResult.missingSkills.length})</span>
            </span>
            <div className="flex flex-wrap gap-1">
              {matchResult.missingSkills.map((skill) => (
                <span
                  key={skill}
                  className="text-[10px] px-2 py-0.5 rounded-md bg-amber-50 dark:bg-amber-950/50 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-900/50"
                >
                  {skill}
                </span>
              ))}
            </div>
          </div>

          {/* Tailored Resume Suggestions */}
          <div className="space-y-1.5 pt-1 border-t border-gray-100 dark:border-gray-800">
            <span className="text-[11px] font-semibold text-gray-800 dark:text-gray-200">
              Tailored Resume Bullets:
            </span>
            <ul className="space-y-1">
              {matchResult.tailoredBullets.map((bullet, idx) => (
                <li
                  key={idx}
                  className="text-[11px] text-gray-600 dark:text-gray-300 bg-gray-50 dark:bg-gray-900/40 p-2 rounded-lg border border-gray-100 dark:border-gray-800 leading-relaxed"
                >
                  • {bullet}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
};
