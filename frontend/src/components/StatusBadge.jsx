export function StatusBadge({ status }) {
  const map = {
    scheduled: { cls: 'badge-green', label: 'Scheduled' },
    rescheduled: { cls: 'badge-blue', label: 'Rescheduled' },
    pending_approval: { cls: 'badge-amber', label: 'Pending Approval' },
    needs_clarification: { cls: 'badge-amber', label: 'Needs Clarification' },
    conflict: { cls: 'badge-red', label: 'Conflict' },
    cancelled: { cls: 'badge-gray', label: 'Cancelled' },
    rejected: { cls: 'badge-gray', label: 'Rejected' },
    completed: { cls: 'badge-purple', label: 'Completed' },
    schedule_request: { cls: 'badge-purple', label: 'Schedule Request' },
    meeting_invitation: { cls: 'badge-green', label: 'Invitation' },
    reschedule_request: { cls: 'badge-blue', label: 'Reschedule' },
    cancellation_request: { cls: 'badge-red', label: 'Cancellation' },
    mention_only: { cls: 'badge-gray', label: 'Mention Only' },
    not_meeting: { cls: 'badge-gray', label: 'Not a Meeting' },
    ignored: { cls: 'badge-gray', label: 'Ignored' },
  };
  const info = map[status] || { cls: 'badge-gray', label: (status || 'unknown').replace(/_/g, ' ') };
  return <span className={`badge ${info.cls}`}>{info.label}</span>;
}

export function formatTimeDisplay(timeStr) {
  if (!timeStr) return 'TBD';
  const [hStr, mStr] = timeStr.split(':');
  const h = parseInt(hStr, 10);
  const m = parseInt(mStr || '0', 10);
  if (Number.isNaN(h)) return timeStr;
  const suffix = h >= 12 ? 'PM' : 'AM';
  const h12 = h % 12 || 12;
  return `${h12}:${String(m).padStart(2, '0')} ${suffix}`;
}
