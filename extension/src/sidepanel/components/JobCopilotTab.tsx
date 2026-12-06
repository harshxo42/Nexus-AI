import React, { useState, useEffect, useRef } from 'react';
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
import { JobContext } from '../../types/messages';
import { API_BASE } from '../../config';
import { authFetch } from '../utils/authFetch';
import { copyTextToClipboard } from '../utils/clipboard';
import { MarkdownRenderer } from './MarkdownRenderer';

const BACKEND_BASE = `${API_BASE}/jobs`;
const MAX_RESUME_BYTES = 5 * 1024 * 1024;
const ALLOWED_RESUME_EXTS = ['.pdf', '.docx', '.txt'];

export const JobCopilotTab: React.FC = () => {
  const { pageContext, selectedJobContext, setSelectedJobContext, accessToken, setIsLoginModalOpen } = useNexusStore();
  const scanRequestSeqRef = useRef(0);
  const matchRequestSeqRef = useRef(0);
  const materialRequestSeqRef = useRef(0);
  const [activeSubTab, setActiveSubTab] = useState<'match' | 'resumes' | 'materials' | 'tracker'>('match');

  // Resumes State
  const [resumes, setResumes] = useState<any[]>([]);
  const [selectedResumeId, setSelectedResumeId] = useState<string>('');
  const [isUploading, setIsUploading] = useState(false);
  const [uploadCategory, setUploadCategory] = useState('Full Stack');
  const [uploadName, setUploadName] = useState('');
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);

  // Match & Job Extractor State (backed by selectedJobContext single source of truth)
  const [jobDescription, setJobDescription] = useState(selectedJobContext?.text || '');
  const [roleTitle, setRoleTitle] = useState(selectedJobContext?.title || '');
  const [companyName, setCompanyName] = useState(selectedJobContext?.company || '');
  const [jobLocation, setJobLocation] = useState(selectedJobContext?.location || '');
  const [isScanningPage, setIsScanningPage] = useState(false);
  const [scanStatus, setScanStatus] = useState<{ kind: 'info' | 'success' | 'warning' | 'error'; text: string } | null>(null);
  const [isMatching, setIsMatching] = useState(false);
  const [matchError, setMatchError] = useState<string | null>(null);
  const [matchResult, setMatchResult] = useState<any | null>(null);
  const [multiRanking, setMultiRanking] = useState<any[] | null>(null);

  // Materials State
  const [materialType, setMaterialType] = useState('cover_letter');
  const [generatedMaterial, setGeneratedMaterial] = useState<any | null>(null);
  const [isGeneratingMaterial, setIsGeneratingMaterial] = useState(false);
  const [materialError, setMaterialError] = useState<string | null>(null);
  const [copiedMaterial, setCopiedMaterial] = useState(false);
  const [isEditingMaterial, setIsEditingMaterial] = useState(false);
  const [editableMaterialText, setEditableMaterialText] = useState('');

  // Applications Tracker State
  const [applications, setApplications] = useState<any[]>([]);
  const [isLoadingApps, setIsLoadingApps] = useState(false);
  const [isSavingApp, setIsSavingApp] = useState(false);
  const [trackerError, setTrackerError] = useState<string | null>(null);

  const getHeaders = (isJson = true) => {
    const headers: Record<string, string> = {};
    if (isJson) headers['Content-Type'] = 'application/json';
    if (accessToken) headers['Authorization'] = `Bearer ${accessToken}`;
    return headers;
  };

  // 1. Fetch user resumes
  const fetchResumes = async () => {
    try {
      const res = await authFetch(`${BACKEND_BASE}/resumes`, { headers: getHeaders() });
      if (res.ok) {
        const data = await res.json();
        setResumes(data);
        if (data.length > 0 && (!selectedResumeId || (selectedResumeId !== 'ALL' && !data.some((r: any) => r.id === selectedResumeId)))) {
          setSelectedResumeId(data[0].id);
        } else if (data.length === 0) {
          setSelectedResumeId('');
        }
      }
    } catch (_) {}
  };

  // 2. Fetch tracked applications
  const fetchApplications = async () => {
    setIsLoadingApps(true);
    setTrackerError(null);
    try {
      const res = await authFetch(`${BACKEND_BASE}/applications`, { headers: getHeaders() });
      if (res.ok) {
        const data = await res.json();
        setApplications(data);
      } else if (res.status === 401) {
        setTrackerError('Sign in to view and persist tracked job applications.');
      }
    } catch (_) {
      setTrackerError('Unable to reach backend tracker.');
    } finally {
      setIsLoadingApps(false);
    }
  };

  useEffect(() => {
    fetchResumes();
    fetchApplications();
  }, [accessToken]);

  const getCanonicalJobKey = (rawUrl?: string): string => {
    if (!rawUrl) return '';
    try {
      const parsed = new URL(rawUrl);
      if (parsed.hostname.toLowerCase().includes('linkedin.com')) {
        const viewMatch = parsed.pathname.match(/\/jobs\/view\/(\d+)/);
        const currentJobId = parsed.searchParams.get('currentJobId');
        const jobId = viewMatch?.[1] || currentJobId;
        if (jobId) return `linkedin:${jobId}`;
      }
      return `${parsed.origin}${parsed.pathname}`;
    } catch {
      return rawUrl;
    }
  };

  // Invalidate stale extracted job context when the active tab navigates to a different job
  useEffect(() => {
    if (!selectedJobContext || !pageContext?.url) return;
    const activeKey = getCanonicalJobKey(pageContext.url);
    const selectedKey = selectedJobContext.jobId
      ? `linkedin:${selectedJobContext.jobId}`
      : getCanonicalJobKey(selectedJobContext.url);
    if (activeKey && selectedKey && activeKey !== selectedKey) {
      scanRequestSeqRef.current += 1;
      matchRequestSeqRef.current += 1;
      materialRequestSeqRef.current += 1;
      setSelectedJobContext(null);
      setRoleTitle('');
      setCompanyName('');
      setJobLocation('');
      setJobDescription('');
      setMatchResult(null);
      setMultiRanking(null);
      setGeneratedMaterial(null);
      setEditableMaterialText('');
      setScanStatus({
        kind: 'info',
        text: 'Selected job changed. Click "Scan Active Tab" to extract the new job posting.',
      });
    }
  }, [pageContext?.url]);

  // Keep local inputs synchronized when selectedJobContext changes (never overwrite from unrelated tab switches)
  useEffect(() => {
    if (selectedJobContext) {
      setRoleTitle(selectedJobContext.title || '');
      setCompanyName(selectedJobContext.company || '');
      setJobLocation(selectedJobContext.location || '');
      setJobDescription(selectedJobContext.text || '');
    }
  }, [selectedJobContext]);

  const handleResumeSelectChange = (nextId: string) => {
    setSelectedResumeId(nextId);
    matchRequestSeqRef.current += 1;
    materialRequestSeqRef.current += 1;
    setMatchResult(null);
    setMultiRanking(null);
    setGeneratedMaterial(null);
    setEditableMaterialText('');
    setCopiedMaterial(false);
    setIsEditingMaterial(false);
    setMatchError(null);
    setMaterialError(null);
  };

  const handleMaterialTypeSelectChange = (nextType: string) => {
    setMaterialType(nextType);
    materialRequestSeqRef.current += 1;
    setGeneratedMaterial(null);
    setEditableMaterialText('');
    setCopiedMaterial(false);
    setIsEditingMaterial(false);
    setMaterialError(null);
  };

  const updateJobContextField = (patch: Partial<JobContext>) => {
    materialRequestSeqRef.current += 1;
    setGeneratedMaterial(null);
    setEditableMaterialText('');
    setCopiedMaterial(false);
    setIsEditingMaterial(false);
    const nextTitle = patch.title !== undefined ? patch.title : roleTitle;
    const nextCompany = patch.company !== undefined ? patch.company : companyName;
    const nextLocation = patch.location !== undefined ? patch.location : jobLocation;
    const nextText = patch.text !== undefined ? patch.text : jobDescription;
    const missingFields: string[] = [];
    if (!nextTitle.trim()) missingFields.push('title');
    if (!nextCompany.trim()) missingFields.push('company');
    if (nextText.trim().length < 100) missingFields.push('text');

    const prevSource = selectedJobContext?.source;
    const nextSource: JobContext['source'] =
      prevSource === 'generic-page' && missingFields.length === 0
        ? 'manual'
        : prevSource || 'manual';

    setSelectedJobContext({
      ...selectedJobContext,
      title: nextTitle,
      company: nextCompany,
      location: nextLocation || undefined,
      employmentType: selectedJobContext?.employmentType,
      workplaceType: selectedJobContext?.workplaceType,
      url: selectedJobContext?.url || pageContext?.url || '',
      jobId: selectedJobContext?.jobId,
      text: nextText,
      source: nextSource,
      confidence: missingFields.length === 0 ? 'high' : missingFields.length === 1 ? 'medium' : 'low',
      missingFields,
      extractedAt: selectedJobContext?.extractedAt || Date.now(),
      isComplete: missingFields.length === 0,
    });
  };

  // Handle Resume Upload (with explicit validation, authFetch, error feedback & input reset)
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const inputEl = e.target;
    const file = inputEl.files?.[0];
    if (!file) return;

    setUploadError(null);
    setUploadSuccess(null);

    const ext = file.name.includes('.') ? `.${file.name.split('.').pop()!.toLowerCase()}` : '';
    if (!ALLOWED_RESUME_EXTS.includes(ext)) {
      setUploadError(`Unsupported file type "${ext || 'unknown'}". Please upload a PDF, DOCX, or TXT file.`);
      inputEl.value = '';
      return;
    }
    if (file.size === 0) {
      setUploadError('The selected file is empty (0 bytes).');
      inputEl.value = '';
      return;
    }
    if (file.size > MAX_RESUME_BYTES) {
      setUploadError(`File exceeds the 5 MB limit (${(file.size / (1024 * 1024)).toFixed(2)} MB).`);
      inputEl.value = '';
      return;
    }

    setIsUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    formData.append('name', uploadName.trim() || file.name.replace(/\.[^/.]+$/, ''));
    formData.append('category', uploadCategory);

    try {
      const res = await authFetch(`${BACKEND_BASE}/resumes/upload`, {
        method: 'POST',
        body: formData,
      });

      if (res.status === 401) {
        setIsLoginModalOpen(true);
        setUploadError('Session expired or not signed in. Please sign in and retry your upload.');
        return;
      }

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setUploadError(data.detail || `Resume upload failed (HTTP ${res.status}).`);
        return;
      }

      const createdResume = data.resume;
      setUploadName('');
      setUploadSuccess(`Uploaded "${createdResume?.name || file.name}" (${createdResume?.parsed_data?.skills?.length || 0} skills detected).`);
      await fetchResumes();
      if (createdResume?.id) {
        setSelectedResumeId(createdResume.id);
      }
    } catch (err: any) {
      setUploadError(err?.message || 'Network error while uploading resume.');
    } finally {
      setIsUploading(false);
      inputEl.value = '';
    }
  };

  // Handle Resume Delete
  const handleDeleteResume = async (id: string) => {
    setUploadError(null);
    setUploadSuccess(null);
    try {
      const res = await authFetch(`${BACKEND_BASE}/resumes/${id}`, {
        method: 'DELETE',
        headers: getHeaders(),
      });
      if (res.ok) {
        const remaining = resumes.filter((r) => r.id !== id);
        setResumes(remaining);
        if (selectedResumeId === id) {
          setSelectedResumeId(remaining[0]?.id || '');
        }
      } else {
        const errBody = await res.json().catch(() => ({}));
        setUploadError(errBody.detail || `Failed to delete resume (HTTP ${res.status}).`);
      }
    } catch (err: any) {
      setUploadError(err?.message || 'Network error while deleting resume.');
    }
  };

  // Scan Active Page for Job Details via background router (handles normal windows & content-script injection)
  const handleScanPage = async () => {
    const reqSeq = ++scanRequestSeqRef.current;
    setIsScanningPage(true);
    setScanStatus({ kind: 'info', text: 'Scanning active tab for job description...' });
    try {
      if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.sendMessage) {
        const resp: any = await new Promise((resolve) => {
          chrome.runtime.sendMessage(
            { type: 'EXTRACT_JOB_DETAILS', requestId: String(reqSeq) },
            (r) => resolve(r)
          );
        });
        // Prevent late async responses from overwriting a newer scan or newly selected job
        if (reqSeq !== scanRequestSeqRef.current) {
          return;
        }
        if (resp?.skippedAuthOrRestricted) {
          setScanStatus({ kind: 'warning', text: 'Unsupported or restricted browser page. Open a job posting tab.' });
          return;
        }
        if (resp?.payload) {
          const ctx: JobContext = resp.payload;
          setSelectedJobContext(ctx);
          setRoleTitle(ctx.title || '');
          setCompanyName(ctx.company || '');
          setJobLocation(ctx.location || '');
          setJobDescription(ctx.text || '');

          const conflictNote = ctx.metadataConflicts?.length
            ? ` Conflict: ${ctx.metadataConflicts.map((c) => c.message).join(' ')}`
            : '';

          if (ctx.source === 'generic-page' && !ctx.isComplete) {
            setScanStatus({
              kind: 'warning',
              text: `${ctx.extractionWarnings?.[0] || 'No structured job posting detected on this page.'} Please fill in Role Title, Company Name, and Job Description manually.`,
            });
          } else if (ctx.missingFields?.length > 0 || ctx.isComplete === false || (ctx.text || '').length < 100) {
            const missingLabel = ctx.missingFields?.length ? ` Missing: ${ctx.missingFields.join(', ')}.` : '';
            setScanStatus({
              kind: 'warning',
              text: `Partial job details extracted (${ctx.source}).${missingLabel}${conflictNote} Review fields below before matching or generating.`,
            });
          } else {
            setScanStatus({
              kind: ctx.metadataConflicts?.length ? 'warning' : 'success',
              text: `Extracted "${ctx.title}" at ${ctx.company} (${ctx.source}, ${ctx.confidence} confidence).${conflictNote}`,
            });
          }
          return;
        }
      }

      if (reqSeq !== scanRequestSeqRef.current) {
        return;
      }
      setScanStatus({
        kind: 'error',
        text: 'Structured job extraction failed — open a supported job posting tab or paste the job description manually.',
      });
    } catch (err: any) {
      if (reqSeq === scanRequestSeqRef.current) {
        setScanStatus({ kind: 'error', text: err?.message || 'Extraction failed.' });
      }
    } finally {
      if (reqSeq === scanRequestSeqRef.current) {
        setIsScanningPage(false);
      }
    }
  };

  // Run Hybrid Match
  const handleRunMatch = async () => {
    setMatchError(null);
    if (resumes.length === 0) {
      setMatchError('No resumes uploaded yet. Upload a PDF, DOCX, or TXT resume in the Resumes tab first.');
      return;
    }
    if (!roleTitle.trim() || !companyName.trim()) {
      setMatchError('Role Title and Company Name are required before running ATS matching.');
      return;
    }
    if (jobDescription.trim().length < 30) {
      setMatchError('Please scan a job posting or paste a job description (at least 30 characters).');
      return;
    }
    if (selectedJobContext?.source === 'generic-page' && !selectedJobContext?.isComplete) {
      setMatchError('Incomplete generic page extraction cannot be scored. Verify or edit the job fields manually first.');
      return;
    }
    const matchSeq = ++matchRequestSeqRef.current;
    setIsMatching(true);
    setMatchResult(null);
    setMultiRanking(null);

    try {
      const body: any = {
        jobDescription,
        jobData: {
          title: roleTitle.trim() || undefined,
          company: companyName.trim() || undefined,
          location: jobLocation.trim() || selectedJobContext?.location || undefined,
          workplace_type: selectedJobContext?.workplaceType || undefined,
          employment_type: selectedJobContext?.employmentType || undefined,
          url: selectedJobContext?.url || pageContext?.url || undefined,
        },
      };
      if (selectedResumeId && selectedResumeId !== 'ALL') {
        body.resumeId = selectedResumeId;
      }

      const res = await authFetch(`${BACKEND_BASE}/match`, {
        method: 'POST',
        headers: getHeaders(),
        body: JSON.stringify(body),
      });

      if (matchSeq !== matchRequestSeqRef.current) {
        return;
      }

      if (res.status === 401) {
        setIsLoginModalOpen(true);
        setMatchError('Authentication required. Please sign in to run ATS matching.');
        return;
      }

      const data = await res.json().catch(() => ({}));
      if (matchSeq !== matchRequestSeqRef.current) {
        return;
      }
      if (!res.ok) {
        setMatchError(data.detail || `ATS match failed (HTTP ${res.status}).`);
        return;
      }

      if (data.ranked_resumes) {
        setMultiRanking(data.ranked_resumes);
        setMatchResult(data.top_match);
      } else {
        setMatchResult(data);
      }
    } catch (err: any) {
      if (matchSeq === matchRequestSeqRef.current) {
        setMatchError(err?.message || 'Network error while running ATS match.');
      }
    } finally {
      if (matchSeq === matchRequestSeqRef.current) {
        setIsMatching(false);
      }
    }
  };

  // Generate Materials (with validation & error surfacing)
  const handleGenerateMaterial = async () => {
    if (isGeneratingMaterial) return;
    setMaterialError(null);

    if (resumes.length === 0) {
      setMaterialError('No resume uploaded. Upload a resume in the Resumes tab before generating materials.');
      return;
    }
    const effectiveResumeId =
      selectedResumeId && selectedResumeId !== 'ALL' ? selectedResumeId : resumes[0]?.id;
    if (!effectiveResumeId) {
      setMaterialError('Please select a source resume.');
      return;
    }
    if (jobDescription.trim().length < 30) {
      setMaterialError('Job description is missing or too short. Scan a job tab or enter job details in Match & ATS first.');
      return;
    }
    if (!roleTitle.trim() || !companyName.trim()) {
      setMaterialError('Role Title and Company Name are required before generating tailored materials. Review the Job Context in Match & ATS.');
      return;
    }
    if (selectedJobContext?.source === 'generic-page' && !selectedJobContext?.isComplete) {
      setMaterialError('Incomplete generic page extraction cannot be used for materials. Verify or edit the job fields manually first.');
      return;
    }

    const matSeq = ++materialRequestSeqRef.current;
    setIsGeneratingMaterial(true);
    setGeneratedMaterial(null);
    setCopiedMaterial(false);
    setIsEditingMaterial(false);

    try {
      const res = await authFetch(`${BACKEND_BASE}/generate`, {
        method: 'POST',
        headers: getHeaders(),
        body: JSON.stringify({
          materialType,
          resumeId: effectiveResumeId,
          jobDescription: jobDescription.trim(),
          jobData: {
            title: roleTitle.trim(),
            company: companyName.trim(),
            location: jobLocation.trim() || selectedJobContext?.location || undefined,
            workplace_type: selectedJobContext?.workplaceType || undefined,
            employment_type: selectedJobContext?.employmentType || undefined,
            url: selectedJobContext?.url || pageContext?.url || undefined,
          },
        }),
      });

      if (matSeq !== materialRequestSeqRef.current) {
        return;
      }

      if (res.status === 401) {
        setIsLoginModalOpen(true);
        setMaterialError('Authentication required. Please sign in and retry.');
        return;
      }

      const data = await res.json().catch(() => ({}));
      if (matSeq !== materialRequestSeqRef.current) {
        return;
      }
      if (!res.ok) {
        setMaterialError(data.detail || `Material generation failed (HTTP ${res.status}).`);
        return;
      }

      setGeneratedMaterial(data);
      setEditableMaterialText(
        typeof data.content === 'string' ? data.content : JSON.stringify(data.content, null, 2)
      );
    } catch (err: any) {
      if (matSeq === materialRequestSeqRef.current) {
        setMaterialError(err?.message || 'Network error during material generation.');
      }
    } finally {
      if (matSeq === materialRequestSeqRef.current) {
        setIsGeneratingMaterial(false);
      }
    }
  };

  // Save to Tracker
  const handleSaveToTracker = async () => {
    const cleanCompany = (companyName || matchResult?.company || '').trim();
    const cleanRole = (roleTitle || matchResult?.role_title || '').trim();
    if (!cleanCompany || !cleanRole) {
      setTrackerError('Company Name and Role Title are required before saving to the Application Tracker.');
      return;
    }
    if (jobDescription.trim().length < 30 || (selectedJobContext?.source === 'generic-page' && !selectedJobContext?.isComplete)) {
      setTrackerError('A clean job description is required before saving to the Application Tracker.');
      return;
    }
    setIsSavingApp(true);
    setTrackerError(null);
    try {
      const body = {
        company: cleanCompany,
        role: cleanRole,
        url: selectedJobContext?.url || pageContext?.url || undefined,
        location: jobLocation.trim() || selectedJobContext?.location || undefined,
        workplace_type: selectedJobContext?.workplaceType?.toLowerCase() || undefined,
        job_description: jobDescription.slice(0, 4000) || undefined,
        match_score: matchResult?.match_score || undefined,
        match_breakdown: matchResult?.breakdown || undefined,
        resume_id: selectedResumeId && selectedResumeId !== 'ALL' ? selectedResumeId : resumes[0]?.id,
        status: 'saved',
      };

      const res = await authFetch(`${BACKEND_BASE}/applications`, {
        method: 'POST',
        headers: getHeaders(),
        body: JSON.stringify(body),
      });

      if (res.ok) {
        await fetchApplications();
        setActiveSubTab('tracker');
      } else {
        const errBody = await res.json().catch(() => ({}));
        setTrackerError(errBody.detail || `Failed to save job (HTTP ${res.status}).`);
      }
    } catch (err: any) {
      setTrackerError(err?.message || 'Network error while saving job.');
    } finally {
      setIsSavingApp(false);
    }
  };

  // Update Application Status in Tracker
  const handleUpdateStatus = async (appId: number, newStatus: string) => {
    try {
      const res = await authFetch(`${BACKEND_BASE}/applications/${appId}`, {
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
      const res = await authFetch(`${BACKEND_BASE}/applications/${appId}`, {
        method: 'DELETE',
        headers: getHeaders(),
      });
      if (res.ok) {
        setApplications((prev) => prev.filter((a) => a.id !== appId));
      }
    } catch (_) {}
  };

  const copyToClipboard = async (text: string) => {
    const res = await copyTextToClipboard(text);
    if (res.ok) {
      setCopiedMaterial(true);
      setTimeout(() => setCopiedMaterial(false), 2000);
    } else {
      setMaterialError(res.error || 'Clipboard copy failed.');
    }
  };

  return (
    <div className="flex flex-col h-full min-h-0 overflow-y-auto overflow-x-hidden px-3 py-3 space-y-3.5 text-xs text-gray-800 dark:text-gray-200 select-text">
      {/* Navigation Sub-Tabs */}
      <div className="flex items-center justify-between border-b border-gray-200 dark:border-gray-800 pb-2">
        <div className="flex flex-wrap gap-1.5">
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
                placeholder="Role Title (e.g. Associate AI Engineer)"
                value={roleTitle}
                onChange={(e) => {
                  setRoleTitle(e.target.value);
                  updateJobContextField({ title: e.target.value });
                }}
                className="w-full px-2.5 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-xs font-semibold"
              />
              <input
                type="text"
                placeholder="Company Name (e.g. Optum)"
                value={companyName}
                onChange={(e) => {
                  setCompanyName(e.target.value);
                  updateJobContextField({ company: e.target.value });
                }}
                className="w-full px-2.5 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-xs font-semibold"
              />
            </div>

            {selectedJobContext && (selectedJobContext.location || selectedJobContext.workplaceType || selectedJobContext.employmentType || selectedJobContext.experienceRequirements) && (
              <div className="flex flex-wrap gap-1.5 text-[10px] text-gray-600 dark:text-gray-300">
                {selectedJobContext.location && (
                  <span className="px-2 py-0.5 rounded bg-gray-100 dark:bg-nexus-darkBg border border-gray-200 dark:border-gray-700">
                    {selectedJobContext.location}
                  </span>
                )}
                {selectedJobContext.workplaceType && (
                  <span className="px-2 py-0.5 rounded bg-gray-100 dark:bg-nexus-darkBg border border-gray-200 dark:border-gray-700">
                    {selectedJobContext.workplaceType}
                  </span>
                )}
                {selectedJobContext.employmentType && (
                  <span className="px-2 py-0.5 rounded bg-gray-100 dark:bg-nexus-darkBg border border-gray-200 dark:border-gray-700">
                    {selectedJobContext.employmentType}
                  </span>
                )}
                {selectedJobContext.experienceRequirements && (
                  <span className="px-2 py-0.5 rounded bg-gray-100 dark:bg-nexus-darkBg border border-gray-200 dark:border-gray-700">
                    {selectedJobContext.experienceRequirements}
                  </span>
                )}
              </div>
            )}

            {selectedJobContext?.metadataConflicts && selectedJobContext.metadataConflicts.length > 0 && (
              <div className="text-[11px] px-2.5 py-1.5 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-200 flex items-start space-x-1.5">
                <AlertTriangle size={13} className="shrink-0 mt-0.5" />
                <span>
                  Metadata conflict: {selectedJobContext.metadataConflicts.map((c) => c.message).join(' ')}
                </span>
              </div>
            )}

            {/* Resume Select */}
            <div className="flex items-center space-x-2">
              <label className="text-[11px] font-medium text-gray-500">Resume:</label>
              <select
                value={selectedResumeId}
                onChange={(e) => handleResumeSelectChange(e.target.value)}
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

            {scanStatus && (
              <div
                className={`p-2 rounded-lg border text-[11px] ${
                  scanStatus.kind === 'success'
                    ? 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-900 text-emerald-700 dark:text-emerald-300'
                    : scanStatus.kind === 'warning'
                    ? 'bg-amber-50 dark:bg-amber-950/30 border-amber-200 dark:border-amber-900 text-amber-800 dark:text-amber-300'
                    : scanStatus.kind === 'error'
                    ? 'bg-rose-50 dark:bg-rose-950/40 border-rose-200 dark:border-rose-900 text-rose-700 dark:text-rose-300'
                    : 'bg-blue-50 dark:bg-blue-950/30 border-blue-200 dark:border-blue-900 text-blue-700 dark:text-blue-300'
                }`}
              >
                {scanStatus.text}
              </div>
            )}

            <textarea
              rows={4}
              placeholder="Paste Job Description text here or scan active tab..."
              value={jobDescription}
              onChange={(e) => {
                setJobDescription(e.target.value);
                updateJobContextField({ text: e.target.value });
              }}
              className="w-full p-2.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-nexus-darkBg text-[11px] font-mono resize-y focus:outline-none focus:ring-1 focus:ring-blue-500 select-text"
            />

            {matchError && (
              <div className="p-2 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900 text-[11px] text-rose-700 dark:text-rose-300">
                {matchError}
              </div>
            )}

            <button
              onClick={handleRunMatch}
              disabled={isMatching || jobDescription.trim().length < 30 || resumes.length === 0}
              className="w-full py-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Sparkles size={13} />
              <span>{isMatching ? 'Benchmarking Alignment...' : 'Calculate Alignment & Rank Resumes'}</span>
            </button>
            <p className="text-[10px] text-gray-400">
              Internal heuristic alignment score for preparation only — not an official employer ATS score.
            </p>
          </div>

          {/* Match Result Display */}
          {matchResult && (
            <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-xl p-3.5 shadow-xs space-y-3">
              <div className="flex items-center justify-between border-b border-gray-100 dark:border-gray-800 pb-2.5">
                <div>
                  <h3 className="font-bold text-gray-900 dark:text-white truncate max-w-[210px]">
                    {matchResult.role_title || roleTitle}
                  </h3>
                  <p className="text-[11px] text-gray-500 dark:text-gray-400">
                    {matchResult.company || companyName}
                    {matchResult.resume_name ? ` · ${matchResult.resume_name}` : ''}
                  </p>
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
                    <div className="col-span-2">
                      <span className="text-gray-500">Project Evidence (15%):</span>{' '}
                      <span className="font-semibold">{matchResult.breakdown.project_evidence_score}%</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Eligibility Warnings & Rationale */}
              {(matchResult.eligibility_rationale || (matchResult.eligibility_warnings && matchResult.eligibility_warnings.length > 0)) && (
                <div className="p-2 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300 text-[11px] flex items-start space-x-1.5">
                  <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                  <div className="space-y-0.5">
                    {matchResult.eligibility_warnings?.map((w: string, i: number) => (
                      <p key={i}>{w}</p>
                    ))}
                    {matchResult.eligibility_rationale && (
                      <p className="text-[10px] opacity-90">{matchResult.eligibility_rationale}</p>
                    )}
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
                        className="p-2 rounded bg-gray-50 dark:bg-nexus-darkBg border border-gray-100 dark:border-gray-800 text-[11px] leading-relaxed select-text"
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
            <p className="text-[11px] text-gray-500">
              Supports PDF, DOCX, and TXT (Max 5MB). SSN and card numbers are masked prior to storage; contact details are preserved for application materials.
            </p>

            {uploadError && (
              <div className="p-2 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900 text-[11px] text-rose-700 dark:text-rose-300">
                {uploadError}
              </div>
            )}

            {uploadSuccess && (
              <div className="p-2 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-900 text-[11px] text-emerald-700 dark:text-emerald-300">
                {uploadSuccess}
              </div>
            )}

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
              Generates company-tailored outreach grounded in your selected resume and job description without fabricating unverified experience.
            </p>

            {materialError && (
              <div className="p-2 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900 text-[11px] text-rose-700 dark:text-rose-300">
                {materialError}
              </div>
            )}

            {resumes.length === 0 && (
              <div className="p-2 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 text-[11px] text-amber-800 dark:text-amber-300">
                Upload a resume in the <strong>Resumes</strong> tab first to enable material generation.
              </div>
            )}

            <div className="p-2 rounded-lg bg-gray-50 dark:bg-nexus-darkBg border border-gray-200 dark:border-gray-700 text-[11px]">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-gray-800 dark:text-gray-200">
                  Target Job: {roleTitle.trim() || 'Missing Role'} {companyName.trim() ? `@ ${companyName.trim()}` : '• Missing Company'}
                </span>
                {selectedJobContext?.confidence && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-50 dark:bg-blue-950/50 text-blue-700 dark:text-blue-300">
                    {selectedJobContext.confidence}
                  </span>
                )}
              </div>
              {(!roleTitle.trim() || !companyName.trim() || jobDescription.trim().length < 30) && (
                <p className="text-[10px] text-amber-700 dark:text-amber-300 mt-1">
                  Scan a job posting or fill Role Title, Company Name, and Job Description in Match &amp; ATS first.
                </p>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[10px] text-gray-500">Material Type</label>
                <select
                  aria-label="Material Type"
                  value={materialType}
                  onChange={(e) => handleMaterialTypeSelectChange(e.target.value)}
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
                  aria-label="Source Resume"
                  value={selectedResumeId && selectedResumeId !== 'ALL' ? selectedResumeId : resumes[0]?.id || ''}
                  onChange={(e) => handleResumeSelectChange(e.target.value)}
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
              disabled={isGeneratingMaterial || resumes.length === 0}
              className="w-full py-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-lg flex items-center justify-center space-x-1.5 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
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
                <div className="flex items-center space-x-1.5">
                  {typeof generatedMaterial.content === 'string' && (
                    <button
                      type="button"
                      onClick={() => setIsEditingMaterial((v) => !v)}
                      className="px-2 py-0.5 rounded bg-gray-100 dark:bg-nexus-darkBg hover:bg-gray-200 text-gray-700 dark:text-gray-300 text-[10px]"
                    >
                      {isEditingMaterial ? 'Preview' : 'Edit'}
                    </button>
                  )}
                  <button
                    onClick={() =>
                      copyToClipboard(
                        typeof generatedMaterial.content === 'string'
                          ? editableMaterialText || generatedMaterial.content
                          : JSON.stringify(generatedMaterial.content, null, 2)
                      )
                    }
                    className="px-2 py-0.5 rounded bg-gray-100 dark:bg-nexus-darkBg hover:bg-gray-200 text-gray-700 dark:text-gray-300 text-[10px] flex items-center space-x-1"
                  >
                    {copiedMaterial ? <Check size={11} className="text-emerald-500" /> : <Copy size={11} />}
                    <span>{copiedMaterial ? 'Copied!' : 'Copy'}</span>
                  </button>
                </div>
              </div>

              {typeof generatedMaterial.content === 'string' ? (
                isEditingMaterial ? (
                  <textarea
                    value={editableMaterialText}
                    onChange={(e) => setEditableMaterialText(e.target.value)}
                    rows={10}
                    className="w-full p-2.5 rounded-lg bg-gray-50 dark:bg-nexus-darkBg border border-gray-200 dark:border-gray-700 font-mono text-[11px] leading-relaxed select-text"
                  />
                ) : (
                  <div className="p-2.5 rounded-lg bg-gray-50 dark:bg-nexus-darkBg border border-gray-100 dark:border-gray-800 text-xs leading-relaxed select-text">
                    <MarkdownRenderer content={editableMaterialText || generatedMaterial.content} />
                  </div>
                )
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

          {trackerError && (
            <div className="p-2 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900 text-[11px] text-rose-700 dark:text-rose-300">
              {trackerError}
            </div>
          )}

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
