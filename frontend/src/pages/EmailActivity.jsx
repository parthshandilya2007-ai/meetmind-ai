import { useCallback, useEffect, useState } from 'react';
import { Mail, RefreshCw, Sparkles } from 'lucide-react';
import { api } from '../services/api';
import { useToast } from '../context/ToastContext';
import { StatusBadge } from '../components/StatusBadge';

export function EmailActivity({ onDataChanged }) {
  const { addToast } = useToast();
  const [emails, setEmails] = useState([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [sample, setSample] = useState({
    sender: 'colleague@example.com',
    subject: 'Project Discussion',
    body: 'Hi, can we schedule a project discussion tomorrow at 3 PM for 30 minutes?',
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getEmailActivity(60);
      setEmails(res.emails || []);
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleBackupSync = async () => {
    setSyncing(true);
    try {
      const res = await api.syncGmail(15);
      addToast(
        `Sync complete: ${res.processed} processed, ${res.meetings_detected} meetings detected, ${res.skipped} skipped.`,
        'success'
      );
      load();
      onDataChanged?.();
    } catch (err) {
      addToast(err.message, 'warning');
    } finally {
      setSyncing(false);
    }
  };

  const handleAnalyze = async (e) => {
    e.preventDefault();
    setAnalyzing(true);
    setAnalysisResult(null);
    try {
      const res = await api.analyzeEmail({
        sender: sample.sender,
        subject: sample.subject,
        body: sample.body,
        save_as_processed: true,
      });
      setAnalysisResult(res);
      addToast(
        res.extraction?.meeting_detected
          ? `Meeting detected (${res.extraction.intent})!`
          : 'Analyzed: no scheduling action needed.',
        res.extraction?.meeting_detected ? 'success' : 'info'
      );
      load();
      onDataChanged?.();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Email Activity</h1>
          <p>Monitor Gmail push-processed emails, run backup sync, or analyze an email message with Gemini AI.</p>
        </div>
        <button className="btn btn-primary" onClick={handleBackupSync} disabled={syncing}>
          <RefreshCw size={15} />
          {syncing ? 'Syncing Gmail...' : 'Run Backup Sync'}
        </button>
      </div>

      <div className="grid-main-side">
        <div className="card" style={{ overflow: 'hidden' }}>
          <div className="card-header">
            <h2 className="card-title">
              <Mail size={17} color="#7c3aed" />
              Processed Emails ({emails.length})
            </h2>
          </div>
          {loading ? (
            <div className="center-loader">
              <span className="spinner" /> Loading email log...
            </div>
          ) : emails.length === 0 ? (
            <div className="empty-state">
              <div className="empty-state-icon">
                <Mail size={22} />
              </div>
              <h4>No processed emails yet</h4>
              <p>Connect Gmail with Pub/Sub push notifications or test the Gemini Email Analyzer on the right.</p>
            </div>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Sender / Subject</th>
                    <th>Intent</th>
                    <th>Result</th>
                    <th>Processed</th>
                  </tr>
                </thead>
                <tbody>
                  {emails.map((em) => (
                    <tr key={em.id}>
                      <td>
                        <div style={{ fontWeight: 600, fontSize: 13.5 }}>{em.subject || '(No Subject)'}</div>
                        <div style={{ fontSize: 12, color: '#64748b' }}>{em.sender}</div>
                        <div style={{ fontSize: 12, color: '#475569', marginTop: 3 }}>{em.snippet}</div>
                      </td>
                      <td>
                        <StatusBadge status={em.intent} />
                      </td>
                      <td>
                        <StatusBadge status={em.status} />
                      </td>
                      <td style={{ fontSize: 12, color: '#64748b', whiteSpace: 'nowrap' }}>
                        {new Date(em.processed_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card" style={{ height: 'fit-content' }}>
          <div className="card-header">
            <h3 className="card-title">
              <Sparkles size={16} color="#7c3aed" />
              Test Email Analyzer
            </h3>
          </div>
          <div className="card-body">
            <form onSubmit={handleAnalyze}>
              <div className="form-group">
                <label className="form-label">Sender</label>
                <input
                  className="form-input"
                  value={sample.sender}
                  onChange={(e) => setSample({ ...sample, sender: e.target.value })}
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">Subject</label>
                <input
                  className="form-input"
                  value={sample.subject}
                  onChange={(e) => setSample({ ...sample, subject: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Email Body</label>
                <textarea
                  className="form-textarea"
                  rows={5}
                  value={sample.body}
                  onChange={(e) => setSample({ ...sample, body: e.target.value })}
                  required
                />
              </div>
              <button type="submit" className="btn btn-primary" style={{ width: '100%' }} disabled={analyzing}>
                {analyzing ? 'Analyzing with Gemini...' : 'Analyze Email with Gemini'}
              </button>
            </form>

            {analysisResult?.extraction && (
              <div style={{ marginTop: 14 }}>
                <div style={{ fontSize: 12.5, fontWeight: 600, marginBottom: 6 }}>
                  Structured Extraction Output
                </div>
                <pre
                  style={{
                    background: '#0f172a',
                    color: '#e2e8f0',
                    padding: 12,
                    borderRadius: 10,
                    overflowX: 'auto',
                    fontSize: 11.5,
                    margin: 0,
                  }}
                >
                  {JSON.stringify(analysisResult.extraction, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
