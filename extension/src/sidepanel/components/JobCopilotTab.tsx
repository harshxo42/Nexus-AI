import React, { useState, useEffect } from 'react';
import {
  Briefcase,
  FileText,
  Sparkles,
  Award,
  CheckCircle2,
  AlertTriangle,
  Upload,
  Trash2,
  Mail,
  Bookmark,
  Copy,
  Check,
  RefreshCw,
  ExternalLink,
} from 'lucide-react';
import { useNexusStore } from '../store/useNexusStore';
import { API_BASE } from '../../config';

const BACKEND_BASE = `${API_BASE}/jobs`;

export const JobCopilotTab: React.FC = () => {
  const { pageContext, accessToken } = useNexusStore();
  const [activeSubTab, setActiveSubTab] = useState<'match' | 'resumes' | 'materials' | 'tracker'>('match');

  // Resumes State
  const [resumes, setResumes] = useState<any[]>([]);
  const [selectedResumeId, setSelectedResumeId] = useState<string>('');
  const [isUploading, setIsUploading] = useState(false);
  const [uploadCategory, setUploadCategory] = useState('Full Stack');
  const [uploadName, setUploadName] = useState('');

  // Match & Job Extractor State
  const [jobDescription, setJobDescription] = useState('');
  const [roleTitle, setRoleTitle] = useState('Software Engineer');
  const [companyName, setCompanyName] = useState('Target Company');
  const [isScanningPage, setIsScanningPage] = useState(false);
  const [isMatching, setIsMatching] = useState(false);
  const [matchResult, setMatchResult] = useState<any | null>(null);
  const [multiRanking, setMultiRanking] = useState<any[] | null>(null);

  // Materials State
  const [materialType, setMaterialType] = useState('cover_letter');
  const [generatedMaterial, setGeneratedMaterial] = useState<any | null>(null);
  const [isGeneratingMaterial, setIsGeneratingMaterial] = useState(false);
  const [copiedMaterial, setCopiedMaterial] = useState(false);

  // Applications Tracker State
  const [applications, setApplications] = useState<any[]>([]);
  const [isLoadingApps, setIsLoadingApps] = useState(false);
  const [isSavingApp, setIsSavingApp] = useState(false);

  const getHeaders = (isJson = true) => {
    const headers: Record<string, string> = {};
    if (isJson) headers['Content-Type'] = 'application/json';
    if (accessToken) headers['Authorization'] = `Bearer ${accessToken}`;
    return headers;
  };

  // 1. Fetch user resumes
  const fetchResumes = async () => {
    try {
      const res = await fetch(`${BACKEND_BASE}/resumes`, { headers: getHeaders() });
      if (res.ok) {
        const data = await res.json();
        setResumes(data);
        if (data.length > 0 && !selectedResumeId) {
          setSelectedResumeId(data[0].id);
        }
      }
    } catch (_) {}
  };

  // 2. Fetch tracked applications
  const fetchApplications = async () => {
    setIsLoadingApps(true);
    try {
      const res = await fetch(`${BACKEND_BASE}/applications`, { headers: getHeaders() });
      if (res.ok) {
        const data = await res.json();
        setApplications(data);
      }
    } catch (_) {
    } finally {
      setIsLoadingApps(false);
    }
  };

  useEffect(() => {
    fetchResumes();
    fetchApplications();
    if (pageContext?.cleanedText) {
      setJobDescription(pageContext.cleanedText.slice(0, 4000));
      setRoleTitle(pageContext.title.slice(0, 50));
      setCompanyName(pageContext.domain);
    }
  }, [pageContext]);

  // Handle Resume Upload
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setIsUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    formData.append('name', uploadName || file.name.replace(/\.[^/.]+$/, ''));
    formData.append('category', uploadCategory);

    try {
      const res = await fetch(`${BACKEND_BASE}/resumes/upload`, {
        method: 'POST',
        headers: getHeaders(false),
        body: formData,
      });
      if (res.ok) {
        setUploadName('');
        await fetchResumes();
        setActiveSubTab('match');
      }
    } catch (err) {
      console.error('Resume upload failed:', err);
    } finally {
      setIsUploading(false);
      e.target.value = '';
    }
  };

  // Handle Resume Delete
  const handleDeleteResume = async (id: string) => {
    try {
      const res = await fetch(`${BACKEND_BASE}/resumes/${id}`, {
        method: 'DELETE',
        headers: getHeaders(),
      });
      if (res.ok) {
        setResumes((prev) => prev.filter((r) => r.id !== id));
        if (selectedResumeId === id) setSelectedResumeId('');
      }
    } catch (_) {}
  };

  // Scan Active Page for Job Details
  const handleScanPage = async () => {
    setIsScanningPage(true);
    try {
      if (typeof chrome !== 'undefined' && chrome.tabs && chrome.tabs.query) {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        if (tab?.id) {
          const resp = await chrome.tabs.sendMessage(tab.id, {
            type: 'EXTRACT_JOB_DETAILS',
            requestId: String(Date.now()),
          });
          if (resp?.payload) {
            setRoleTitle(resp.payload.title || 'Role');
            setCompanyName(resp.payload.company || 'Company');
            setJobDescription(resp.payload.text || '');
            setIsScanningPage(false);
            return;
          }
        }
      }

      // Fallback
      if (pageContext?.cleanedText) {
        setJobDescription(pageContext.cleanedText);
        setRoleTitle(pageContext.title || 'Role');
        setCompanyName(pageContext.domain || 'Target Company');
      }
    } catch (_) {
      if (pageContext?.cleanedText) {
        setJobDescription(pageContext.cleanedText);
      }
    } finally {
      setIsScanningPage(false);
    }
  };

  // Run Hybrid Match
  const handleRunMatch = async () => {
    if (!jobDescription.trim()) return;
    setIsMatching(true);
    setMatchResult(null);
    setMultiRanking(null);

    try {
      const body: any = {
        jobDescription,
      };
      if (selectedResumeId && selectedResumeId !== 'ALL') {
        body.resumeId = selectedResumeId;
      }

      const res = await fetch(`${BACKEND_BASE}/match`, {
        method: 'POST',
        headers: getHeaders(),
        body: JSON.stringify(body),
      });

      if (res.ok) {
        const data = await res.json();
        if (data.ranked_resumes) {
          setMultiRanking(data.ranked_resumes);
          setMatchResult(data.top_match);
        } else {
          setMatchResult(data);
        }
      }
    } catch (err) {
      console.error('Match failed:', err);
    } finally {
      setIsMatching(false);
    }
  };

  // Generate Materials
  const handleGenerateMaterial = async () => {
    setIsGeneratingMaterial(true);
    setGeneratedMaterial(null);
    setCopiedMaterial(false);

    try {
      const body: any = {
        materialType,
        jobDescription: jobDescription || `${roleTitle} at ${companyName}`,
      };
      if (selectedResumeId && selectedResumeId !== 'ALL') {
        body.resumeId = selectedResumeId;
      }

      const res = await fetch(`${BACKEND_BASE}/generate`, {
        method: 'POST',
        headers: getHeaders(),
        body: JSON.stringify(body),
      });

      if (res.ok) {
        const data = await res.json();
        setGeneratedMaterial(data);
      }
    } catch (err) {
      console.error('Generation failed:', err);
    } finally {
      setIsGeneratingMaterial(false);
    }
  };

  // Save to Tracker
  const handleSaveToTracker = async () => {
    setIsSavingApp(true);
    try {
      const body = {
        company: companyName || matchResult?.company || 'Target Company',
        role: roleTitle || matchResult?.role_title || 'Software Engineer',
        url: pageContext?.url || undefined,
        match_score: matchResult?.match_score || 85,
        match_breakdown: matchResult?.breakdown || undefined,
        resume_id: selectedResumeId !== 'ALL' ? selectedResumeId : undefined,
        status: 'saved',
      };

      const res = await fetch(`${BACKEND_BASE}/applications`, {
        method: 'POST',
        headers: getHeaders(),
        body: JSON.stringify(body),
      });

      if (res.ok) {
        await fetchApplications();
        setActiveSubTab('tracker');
      }
    } catch (err) {
      console.error('Save application failed:', err);
    } finally {
      setIsSavingApp(false);
    }
  };

  // Update Application Status in Tracker
  const handleUpdateStatus = async (appId: number, newStatus: string) => {
    try {
      const res = await fetch(`${BACKEND_BASE}/applications/${appId}`, {
        method: 'PATCH',
        headers: getHeaders(),
        body: JSON.stringify({ status: newStatus }),
      });
      if (res.ok) {
        setApplications((prev) =>
          prev.map((a) => (a.id === appId ? { ...a, status: newStatus } : a))
        );
      }
    } catch (_) {}
  };

  // Delete Application
  const handleDeleteApp = async (appId: number) => {
    try {
      const res = await fetch(`${BACKEND_BASE}/applications/${appId}`, {
        method: 'DELETE',
        headers: getHeaders(),
      });
      if (res.ok) {
        setApplications((prev) => prev.filter((a) => a.id !== appId));
      }
    } catch (_) {}
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedMaterial(true);
    setTimeout(() => setCopiedMaterial(false), 2000);
  };

  return (
    <div className="flex flex-col h-[calc(100vh-140px)] overflow-y-auto px-4 py-3 space-y-3.5 text-xs text-gray-800 dark:text-gray-200">
      {/* Navigation Sub-Tabs */}
      <div className="flex items-center justify-between border-b border-gray-200 dark:border-gray-800 pb-2">
        <div className="flex space-x-1.5">
          <button
            onClick={() => setActiveSubTab('match')}
            className={`px-2.5 py-1 rounded-md font-semibold text-[11px] flex items-center space-x-1 transition-colors ${
              activeSubTab === 'match'
                ? 'bg-blue-600 text-white'
                : 'bg-gray-100 dark:bg-nexus-darkCard hover:bg-gray-200 dark:hover:bg-nexus-darkBorder text-gray-600 dark:text-gray-300'
            }`}
          >
            <Sparkles size={12} />
            <span>Match & ATS</span>
          </button>
          <button
            onClick={() => setActiveSubTab('resumes')}
            className={`px-2.5 py-1 rounded-md font-semibold text-[11px] flex items-center space-x-1 transition-colors ${
              activeSubTab === 'resumes'
                ? 'bg-blue-600 text-white'
                : 'bg-gray-100 dark:bg-nexus-darkCard hover:bg-gray-200 dark:hover:bg-nexus-darkBorder text-gray-600 dark:text-gray-300'
            }`}
          >
            <FileText size={12} />
            <span>Resumes ({resumes.length})</span>
          </button>
          <button
            onClick={() => setActiveSubTab('materials')}
            className={`px-2.5 py-1 rounded-md font-semibold text-[11px] flex items-center space-x-1 transition-colors ${
              activeSubTab === 'materials'
                ? 'bg-blue-600 text-white'
                : 'bg-gray-100 dark:bg-nexus-darkCard hover:bg-gray-200 dark:hover:bg-nexus-darkBorder text-gray-600 dark:text-gray-300'
            }`}
          >
            <Mail size={12} />
            <span>Materials</span>
          </button>
          <button
            onClick={() => setActiveSubTab('tracker')}
            className={`px-2.5 py-1 rounded-md font-semibold text-[11px] flex items-center space-x-1 transition-colors ${
              activeSubTab === 'tracker'
                ? 'bg-blue-600 text-white'
                : 'bg-gray-100 dark:bg-nexus-darkCard hover:bg-gray-200 dark:hover:bg-nexus-darkBorder text-gray-600 dark:text-gray-300'
            }`}
          >
            <Bookmark size={12} />
            <span>Tracker ({applications.length})</span>
          </button>
        </div>
      </div>

      {/* VIEW 1: MATCH & ATS BENCHMARK */}
      {activeSubTab === 'match' && (
        <div className="space-y-3.5">
          {/* Target Job Header Card */}
          <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
                <Briefcase size={14} className="text-blue-500" />
                <span>Job Description Analyzer</span>
              </span>
              <button
                onClick={handleScanPage}
                disabled={isScanningPage}
                className="text-[11px] px-2 py-0.5 rounded bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 font-semibold border border-blue-200 dark:border-blue-800 hover:bg-blue-100 flex items-center space-x-1"
              >
                <RefreshCw size={11} className={isScanningPage ? 'animate-spin' : ''} />
                <span>{isScanningPage ? 'Scanning...' : 'Scan Active Tab'}</span>
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="Role Title"
                value={roleTitle}
                onChange={(e) => setRoleTitle(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-xs font-semibold"
              />
              <input
                type="text"
                placeholder="Company"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-xs font-semibold"
              />
            </div>

            {/* Resume Select */}
            <div className="flex items-center space-x-2">
              <label className="text-[11px] font-medium text-gray-500">Resume:</label>
              <select
                value={selectedResumeId}
                onChange={(e) => setSelectedResumeId(e.target.value)}
                className="flex-1 px-2 py-1 rounded-md border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-xs"
              >
                <option value="ALL">Auto-Rank All Resumes</option>
                {resumes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} ({r.category})
                  </option>
                ))}
              </select>
            </div>

            <textarea
              rows={4}
              placeholder="Paste Job Description text here or scan active tab..."
              value={jobDescription}
              onChange={(e) => setJobDescription(e.target.value)}
              className="w-full p-2.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-[11px] font-mono resize-none focus:outline-none focus:ring-1 focus:ring-blue-500"
            />

            <button
              onClick={handleRunMatch}
              disabled={isMatching || !jobDescription.trim()}
              className="w-full py-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors disabled:opacity-50"
            >
              <Sparkles size={13} />
              <span>{isMatching ? 'Benchmarking ATS Alignment...' : 'Calculate ATS & Match Score'}</span>
            </button>
          </div>

          {/* Match Result Display */}
          {matchResult && (
            <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3.5 shadow-xs space-y-3">
              <div className="flex items-center justify-between border-b border-gray-100 dark:border-gray-800 pb-2.5">
                <div>
                  <h3 className="font-bold text-gray-900 dark:text-white truncate max-w-[210px]">
                    {matchResult.role_title || roleTitle}
                  </h3>
                  <p className="text-[11px] text-gray-500 dark:text-gray-400">{matchResult.company || companyName}</p>
                </div>
                <div className="flex items-center space-x-1 px-3 py-1 rounded-xl bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-900/50">
                  <Award size={15} className="text-blue-600 dark:text-blue-400" />
                  <span className="font-extrabold text-sm text-blue-700 dark:text-blue-300">
                    {matchResult.match_score}%
                  </span>
                </div>
              </div>

              {/* Component Score Breakdown */}
              {matchResult.breakdown && (
                <div className="space-y-1.5 bg-gray-50 dark:bg-nexus-darkBg/60 p-2.5 rounded-lg border border-gray-100 dark:border-gray-800">
                  <span className="text-[10px] uppercase font-bold tracking-wider text-gray-500">
                    Explainable Score Breakdown
                  </span>
                  <div className="grid grid-cols-2 gap-2 text-[11px] pt-1">
                    <div>
                      <span className="text-gray-500">Required Skills (35%):</span>{' '}
                      <span className="font-semibold">{matchResult.breakdown.required_skills_score}%</span>
                    </div>
                    <div>
                      <span className="text-gray-500">Preferred Skills (15%):</span>{' '}
                      <span className="font-semibold">{matchResult.breakdown.preferred_skills_score}%</span>
                    </div>
                    <div>
                      <span className="text-gray-500">Semantic Vector (20%):</span>{' '}
                      <span className="font-semibold">{matchResult.breakdown.semantic_similarity_score}%</span>
                    </div>
                    <div>
                      <span className="text-gray-500">Experience (15%):</span>{' '}
                      <span className="font-semibold">{matchResult.breakdown.eligibility_score}%</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Eligibility Warnings */}
              {matchResult.eligibility_warnings && matchResult.eligibility_warnings.length > 0 && (
                <div className="p-2 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300 text-[11px] flex items-start space-x-1.5">
                  <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                  <div>
                    {matchResult.eligibility_warnings.map((w: string, i: number) => (
                      <p key={i}>{w}</p>
                    ))}
                  </div>
                </div>
              )}

              {/* Matched Skills */}
              <div className="space-y-1">
                <span className="font-semibold text-emerald-600 dark:text-emerald-400 flex items-center space-x-1">
                  <CheckCircle2 size={12} />
                  <span>Matched Skills ({matchResult.matched_required_skills?.length || 0})</span>
                </span>
                <div className="flex flex-wrap gap-1">
                  {matchResult.matched_required_skills?.map((s: string) => (
                    <span
                      key={s}
                      className="px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800 text-[10px]"
                    >
                      {s}
                    </span>
                  ))}
                </div>
              </div>

              {/* Missing Skills */}
              {matchResult.missing_required_skills && matchResult.missing_required_skills.length > 0 && (
                <div className="space-y-1">
                  <span className="font-semibold text-rose-600 dark:text-rose-400 flex items-center space-x-1">
                    <AlertTriangle size={12} />
                    <span>Missing Skills ({matchResult.missing_required_skills.length})</span>
                  </span>
                  <div className="flex flex-wrap gap-1">
                    {matchResult.missing_required_skills.map((s: string) => (
                      <span
                        key={s}
                        className="px-2 py-0.5 rounded-full bg-rose-50 dark:bg-rose-950/50 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800 text-[10px]"
                      >
                        {s}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Tailored Bullets */}
              {matchResult.tailored_bullets && (
                <div className="space-y-1.5 pt-1">
                  <span className="font-semibold text-blue-600 dark:text-blue-400 flex items-center space-x-1">
                    <Sparkles size={12} />
                    <span>Tailored Resume Bullet Suggestions</span>
                  </span>
                  <div className="space-y-1">
                    {matchResult.tailored_bullets.map((b: string, i: number) => (
                      <div
                        key={i}
                        className="p-2 rounded bg-gray-50 dark:bg-nexus-darkBg border border-gray-100 dark:border-gray-800 text-[11px] leading-relaxed select-all"
                      >
                        • {b}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Save to Tracker Action */}
              <button
                onClick={handleSaveToTracker}
                disabled={isSavingApp}
                className="w-full py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg hover:bg-gray-100 font-semibold flex items-center justify-center space-x-1 transition-colors"
              >
                <Bookmark size={12} />
                <span>{isSavingApp ? 'Saving...' : 'Save Job to Application Tracker'}</span>
              </button>
            </div>
          )}

          {/* Multi-Resume Ranking */}
          {multiRanking && multiRanking.length > 1 && (
            <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2">
              <span className="font-bold text-gray-900 dark:text-white flex items-center space-x-1">
                <Award size={13} className="text-amber-500" />
                <span>Multi-Resume Comparative Ranking</span>
              </span>
              <div className="space-y-1.5">
                {multiRanking.map((item, idx) => (
                  <div
                    key={item.resume_id || idx}
                    className="p-2 rounded-lg border border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-nexus-darkBg flex items-center justify-between"
                  >
                    <div>
                      <span className="font-bold text-[11px]">
                        #{item.rank} {item.resume_name} ({item.resume_category})
                      </span>
                      <p className="text-[10px] text-gray-500">{item.rank_rationale}</p>
                    </div>
                    <span className="font-extrabold text-xs text-blue-600 dark:text-blue-400">
                      {item.match_score}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* VIEW 2: RESUME MANAGER */}
      {activeSubTab === 'resumes' && (
        <div className="space-y-3.5">
          {/* Upload Card */}
          <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2.5">
            <span className="font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
              <Upload size={14} className="text-blue-500" />
              <span>Upload New Resume</span>
            </span>
            <p className="text-[11px] text-gray-500">Supports PDF, DOCX, and TXT (Max 5MB). PII is automatically sanitized.</p>

            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="Resume Profile Name (Optional)"
                value={uploadName}
                onChange={(e) => setUploadName(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-xs"
              />
              <select
                value={uploadCategory}
                onChange={(e) => setUploadCategory(e.target.value)}
                className="w-full px-2 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-xs"
              >
                <option value="Full Stack">Full Stack</option>
                <option value="Backend">Backend / Distributed Systems</option>
                <option value="AI / ML">AI / Machine Learning</option>
                <option value="Frontend">Frontend / Mobile</option>
                <option value="DevOps">DevOps / Cloud</option>
                <option value="General">General</option>
              </select>
            </div>

            <label className="border-2 border-dashed border-gray-200 dark:border-gray-700 hover:border-blue-500 rounded-xl p-4 flex flex-col items-center justify-center cursor-pointer transition-colors bg-gray-50/50 dark:bg-nexus-darkBg/40">
              <Upload size={20} className="text-gray-400 mb-1" />
              <span className="font-semibold text-[11px] text-gray-700 dark:text-gray-300">
                {isUploading ? 'Parsing & Structuring Document...' : 'Select PDF, DOCX, or TXT File'}
              </span>
              <input
                type="file"
                accept=".pdf,.docx,.txt"
                onChange={handleFileUpload}
                disabled={isUploading}
                className="hidden"
              />
            </label>
          </div>

          {/* Resumes List */}
          <div className="space-y-2">
            <span className="font-bold text-gray-900 dark:text-white flex items-center justify-between">
              <span>Managed Resume Profiles ({resumes.length})</span>
              <button onClick={fetchResumes} className="text-gray-400 hover:text-gray-600">
                <RefreshCw size={11} />
              </button>
            </span>

            {resumes.length === 0 ? (
              <div className="text-center p-4 border border-gray-100 dark:border-gray-800 rounded-xl text-gray-400">
                No resumes uploaded yet. Upload a PDF or DOCX to enable ATS analysis.
              </div>
            ) : (
              resumes.map((r) => (
                <div
                  key={r.id}
                  className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <h4 className="font-bold text-gray-900 dark:text-white text-xs">{r.name}</h4>
                      <p className="text-[10px] text-gray-500">
                        {r.filename} • {r.category} • ~{r.estimated_years_experience || 2} yrs exp
                      </p>
                    </div>
                    <button
                      onClick={() => handleDeleteResume(r.id)}
                      className="p-1 text-gray-400 hover:text-rose-500 transition-colors"
                      title="Delete Resume"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>

                  {/* Skills badges */}
                  <div className="flex flex-wrap gap-1">
                    {r.skills?.slice(0, 8).map((s: string) => (
                      <span
                        key={s}
                        className="px-1.5 py-0.5 rounded bg-gray-100 dark:bg-nexus-darkBg text-gray-700 dark:text-gray-300 text-[9px] font-mono"
                      >
                        {s}
                      </span>
                    ))}
                    {r.skills?.length > 8 && (
                      <span className="text-[9px] text-gray-400">+{r.skills.length - 8} more</span>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* VIEW 3: APPLICATION MATERIALS GENERATOR */}
      {activeSubTab === 'materials' && (
        <div className="space-y-3.5">
          <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2.5">
            <span className="font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
              <Mail size={14} className="text-blue-500" />
              <span>Grounded Material Generator</span>
            </span>
            <p className="text-[11px] text-gray-500">
              Generates company-tailored outreach strictly grounded in your verified resume achievements with zero hallucinations.
            </p>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[10px] text-gray-500">Material Type</label>
                <select
                  value={materialType}
                  onChange={(e) => setMaterialType(e.target.value)}
                  className="w-full mt-0.5 px-2 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-xs font-semibold"
                >
                  <option value="cover_letter">Cover Letter</option>
                  <option value="cold_email">Recruiter Cold Outreach</option>
                  <option value="hiring_manager_pitch">Hiring Manager Pitch</option>
                  <option value="qa_answers">Application Q&A Answers</option>
                  <option value="interview_prep">Role-Specific Interview Prep</option>
                </select>
              </div>

              <div>
                <label className="text-[10px] text-gray-500">Source Resume</label>
                <select
                  value={selectedResumeId}
                  onChange={(e) => setSelectedResumeId(e.target.value)}
                  className="w-full mt-0.5 px-2 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-xs"
                >
                  {resumes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <button
              onClick={handleGenerateMaterial}
              disabled={isGeneratingMaterial}
              className="w-full py-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors disabled:opacity-50"
            >
              <Sparkles size={13} />
              <span>{isGeneratingMaterial ? 'Drafting Material...' : 'Generate Grounded Materials'}</span>
            </button>
          </div>

          {/* Generated Material Preview */}
          {generatedMaterial && (
            <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2.5">
              <div className="flex items-center justify-between border-b border-gray-100 dark:border-gray-800 pb-2">
                <span className="font-bold text-gray-900 dark:text-white uppercase tracking-wider text-[10px]">
                  {generatedMaterial.material_type?.replace('_', ' ')}
                </span>
                <button
                  onClick={() =>
                    copyToClipboard(
                      typeof generatedMaterial.content === 'string'
                        ? generatedMaterial.content
                        : JSON.stringify(generatedMaterial.content, null, 2)
                    )
                  }
                  className="px-2 py-0.5 rounded bg-gray-100 dark:bg-nexus-darkBg hover:bg-gray-200 text-gray-700 dark:text-gray-300 text-[10px] flex items-center space-x-1"
                >
                  {copiedMaterial ? <Check size={11} className="text-emerald-500" /> : <Copy size={11} />}
                  <span>{copiedMaterial ? 'Copied!' : 'Copy'}</span>
                </button>
              </div>

              {typeof generatedMaterial.content === 'string' ? (
                <div className="p-2.5 rounded-lg bg-gray-50 dark:bg-nexus-darkBg border border-gray-100 dark:border-gray-800 font-mono text-[11px] leading-relaxed whitespace-pre-wrap select-all">
                  {generatedMaterial.content}
                </div>
              ) : Array.isArray(generatedMaterial.content) ? (
                <div className="space-y-2">
                  {generatedMaterial.content.map((item: any, idx: number) => (
                    <div
                      key={idx}
                      className="p-2.5 rounded-lg bg-gray-50 dark:bg-nexus-darkBg border border-gray-100 dark:border-gray-800 space-y-1"
                    >
                      <span className="font-bold text-[11px] text-blue-600 dark:text-blue-400">
                        {item.question || item.category}
                      </span>
                      {item.answer && <p className="text-[11px] leading-relaxed">{item.answer}</p>}
                      {item.talking_points && (
                        <ul className="list-disc pl-4 text-[10px] text-gray-600 dark:text-gray-400 space-y-0.5">
                          {item.talking_points.map((tp: string, j: number) => (
                            <li key={j}>{tp}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          )}
        </div>
      )}

      {/* VIEW 4: APPLICATION TRACKER */}
      {activeSubTab === 'tracker' && (
        <div className="space-y-3.5">
          <div className="flex items-center justify-between">
            <span className="font-bold text-gray-900 dark:text-white flex items-center space-x-1.5">
              <Bookmark size={14} className="text-blue-500" />
              <span>Tracked Job Pipeline ({applications.length})</span>
            </span>
            <button onClick={fetchApplications} className="text-gray-400 hover:text-gray-600">
              <RefreshCw size={12} className={isLoadingApps ? 'animate-spin' : ''} />
            </button>
          </div>

          {applications.length === 0 ? (
            <div className="text-center p-6 border border-gray-100 dark:border-gray-800 rounded-xl text-gray-400">
              No applications tracked yet. Scan any job post and click &quot;Save Job to Application Tracker&quot;.
            </div>
          ) : (
            applications.map((app) => (
              <div
                key={app.id}
                className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3 shadow-xs space-y-2"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <h4 className="font-bold text-gray-900 dark:text-white text-xs">{app.role}</h4>
                    <p className="text-[11px] text-gray-500">
                      {app.company} {app.location ? `• ${app.location}` : ''}
                    </p>
                  </div>
                  {app.match_score && (
                    <span className="px-2 py-0.5 rounded-full bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 font-extrabold text-[10px] border border-blue-200 dark:border-blue-900">
                      {app.match_score}% Match
                    </span>
                  )}
                </div>

                <div className="flex items-center justify-between pt-1 border-t border-gray-100 dark:border-gray-800">
                  <div className="flex items-center space-x-1.5">
                    <span className="text-[10px] text-gray-400">Status:</span>
                    <select
                      value={app.status}
                      onChange={(e) => handleUpdateStatus(app.id, e.target.value)}
                      className="px-2 py-0.5 rounded border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-[10px] font-semibold"
                    >
                      <option value="saved">Saved</option>
                      <option value="applied">Applied</option>
                      <option value="interviewing">Interviewing</option>
                      <option value="offered">Offered</option>
                      <option value="rejected">Rejected</option>
                    </select>
                  </div>

                  <div className="flex items-center space-x-1">
                    {app.url && (
                      <a
                        href={app.url}
                        target="_blank"
                        rel="noreferrer"
                        className="p-1 text-gray-400 hover:text-blue-500"
                        title="Open Original Job Link"
                      >
                        <ExternalLink size={12} />
                      </a>
                    )}
                    <button
                      onClick={() => handleDeleteApp(app.id)}
                      className="p-1 text-gray-400 hover:text-rose-500"
                      title="Remove Job"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};
