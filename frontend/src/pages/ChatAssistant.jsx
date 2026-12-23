import { useEffect, useRef, useState } from 'react';
import { Bot, Calendar, Clock, Send, Sparkles, User } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { StatusBadge, formatTimeDisplay } from '../components/StatusBadge';

const SAMPLE_PROMPTS = [
  'Schedule a project discussion tomorrow at 3 PM for 30 minutes',
  'Find a free slot next Monday for a 45 minute sync',
  'Show my upcoming meetings',
  'Reschedule my project discussion to Friday at 4 PM',
  'Cancel my project discussion meeting',
];

export function ChatAssistant({ onDataChanged }) {
  const { user, health } = useAuth();
  const { addToast } = useToast();
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content:
        `Hi ${user?.name?.split(' ')[0] || 'there'}! I'm MeetMind AI, your meeting assistant.\n` +
        `Ask me to schedule meetings, find free slots, reschedule, cancel, or summarize your upcoming calendar. ` +
        `All dates & times use your timezone (${user?.timezone || 'Asia/Kolkata'}).`,
    },
  ]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const sendMessage = async (textToSend) => {
    const text = (textToSend ?? input).trim();
    if (!text || sending) return;

    const history = messages.map((m) => ({
      role: m.role === 'assistant' ? 'assistant' : 'user',
      content: m.content,
    }));

    setMessages((prev) => [...prev, { role: 'user', content: text }]);
    setInput('');
    setSending(true);

    try {
      const res = await api.chat(text, history);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.reply,
          intent: res.intent,
          action_taken: res.action_taken,
          meeting: res.meeting,
          meetings: res.meetings,
          suggested_slots: res.suggested_slots,
          extraction: res.extraction,
          warnings: res.warnings,
        },
      ]);
      if (res.meeting) onDataChanged?.();
    } catch (err) {
      addToast(err.message || 'Chat request failed.', 'error');
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `Sorry, I couldn't process that request: ${err.message}`,
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    sendMessage();
  };

  const handleApproveInline = async (meetingId) => {
    try {
      await api.approveMeeting(meetingId);
      addToast('Meeting approved and scheduled!', 'success');
      onDataChanged?.();
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const geminiReady = health?.services?.gemini?.configured;

  return (
    <div>
      {!geminiReady && (
        <div className="banner banner-amber">
          <div>
            <strong>Gemini AI key missing.</strong> Add a valid <code>GEMINI_API_KEY</code> in{' '}
            <code>backend/.env</code> and restart the backend to enable live AI chat extraction.
          </div>
        </div>
      )}

      <div className="chat-layout">
        <div className="chat-panel">
          <div className="card-header">
            <h2 className="card-title">
              <Sparkles size={17} color="#7c3aed" />
              MeetMind AI Chat Assistant
            </h2>
            <span className={`badge ${geminiReady ? 'badge-green' : 'badge-amber'}`}>
              {geminiReady ? health?.services?.gemini?.model || 'Gemini Ready' : 'Key Required'}
            </span>
          </div>

          <div className="chat-messages">
            {messages.map((msg, idx) => (
              <div key={idx} className={`chat-bubble-row ${msg.role === 'user' ? 'user' : ''}`}>
                <div className={`chat-avatar ${msg.role === 'user' ? 'user' : 'ai'}`}>
                  {msg.role === 'user' ? <User size={15} /> : <Bot size={16} />}
                </div>

                <div style={{ minWidth: 0, flex: 1 }}>
                  <div className={`chat-bubble ${msg.role === 'user' ? 'user' : 'ai'}`}>
                    {msg.content}
                  </div>

                  {msg.meeting && (
                    <div className="chat-structured-card">
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                        <strong style={{ fontSize: 13.5 }}>{msg.meeting.title}</strong>
                        <StatusBadge status={msg.meeting.status} />
                      </div>
                      <div className="meeting-meta">
                        <span>
                          <Calendar size={13} /> {msg.meeting.date || 'Date TBD'}
                        </span>
                        <span>
                          <Clock size={13} /> {formatTimeDisplay(msg.meeting.start_time)} ({msg.meeting.duration_minutes}m)
                        </span>
                        <span>{msg.meeting.platform}</span>
                      </div>
                      {msg.meeting.status === 'pending_approval' && (
                        <div style={{ marginTop: 9 }}>
                          <button
                            className="btn btn-success btn-sm"
                            onClick={() => handleApproveInline(msg.meeting.id)}
                          >
                            Approve & Schedule
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {msg.suggested_slots?.length > 0 && (
                    <div className="chat-structured-card">
                      <div style={{ fontWeight: 600, fontSize: 12.5, color: '#475569' }}>
                        Suggested Free Slots
                      </div>
                      <div className="slot-chips">
                        {msg.suggested_slots.map((s, sIdx) => (
                          <button
                            key={sIdx}
                            className="slot-chip"
                            onClick={() =>
                              sendMessage(`Schedule this meeting on ${s.date} at ${s.start_time}`)
                            }
                          >
                            {s.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {msg.meetings?.length > 0 && !msg.meeting && (
                    <div className="chat-structured-card">
                      <div style={{ fontWeight: 600, fontSize: 12.5, marginBottom: 6, color: '#475569' }}>
                        Upcoming Meetings ({msg.meetings.length})
                      </div>
                      {msg.meetings.slice(0, 5).map((m) => (
                        <div
                          key={m.id}
                          style={{
                            display: 'flex',
                            justifyContent: 'space-between',
                            padding: '5px 0',
                            borderTop: '1px solid #f1f5f9',
                            fontSize: 12.5,
                          }}
                        >
                          <span>
                            <strong>{m.title}</strong> · {m.date || 'TBD'} {formatTimeDisplay(m.start_time)}
                          </span>
                          <StatusBadge status={m.status} />
                        </div>
                      ))}
                    </div>
                  )}

                  {msg.extraction && msg.role === 'assistant' && (
                    <details style={{ marginTop: 6, fontSize: 12, color: '#64748b' }}>
                      <summary style={{ cursor: 'pointer' }}>
                        View structured Gemini JSON ({msg.intent})
                      </summary>
                      <pre
                        style={{
                          background: '#0f172a',
                          color: '#e2e8f0',
                          padding: 10,
                          borderRadius: 8,
                          overflowX: 'auto',
                          marginTop: 6,
                          fontSize: 11.5,
                        }}
                      >
                        {JSON.stringify(msg.extraction, null, 2)}
                      </pre>
                    </details>
                  )}
                </div>
              </div>
            ))}

            {sending && (
              <div className="chat-bubble-row">
                <div className="chat-avatar ai">
                  <Bot size={16} />
                </div>
                <div className="chat-bubble ai" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span className="spinner" /> Thinking with Gemini AI...
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <form className="chat-input-bar" onSubmit={handleSubmit}>
            <input
              className="form-input"
              placeholder='Try "Schedule a project discussion tomorrow at 3 PM for 30 minutes"'
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={sending}
            />
            <button type="submit" className="btn btn-primary" disabled={sending || !input.trim()}>
              <Send size={15} />
              Send
            </button>
          </form>
        </div>

        <div className="card" style={{ height: 'fit-content' }}>
          <div className="card-header">
            <h3 className="card-title">Try Asking</h3>
          </div>
          <div className="card-body">
            {SAMPLE_PROMPTS.map((p) => (
              <button key={p} className="prompt-suggestion" onClick={() => sendMessage(p)}>
                {p}
              </button>
            ))}
            <div
              style={{
                marginTop: 14,
                paddingTop: 12,
                borderTop: '1px solid #e5e7ef',
                fontSize: 12,
                color: '#64748b',
                lineHeight: 1.5,
              }}
            >
              <strong>Safety rule:</strong> Current mode is{' '}
              <span className="badge badge-purple">{user?.automation?.mode || 'approval'}</span>.
              Missing dates, times, or emails are never invented.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
