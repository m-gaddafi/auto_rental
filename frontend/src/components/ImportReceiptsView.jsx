import React, { useState } from 'react';
import {
  FileSpreadsheet,
  Upload,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  RotateCw,
  ArrowRight,
  FileText
} from 'lucide-react';
import { api } from '../api';

export default function ImportReceiptsView({
  units,
  setActiveTab,
  showToast,
  onRefreshStats
}) {
  const [file, setFile] = useState(null);
  const [parsing, setParsing] = useState(false);
  const [preview, setPreview] = useState([]);
  const [failedRows, setFailedRows] = useState([]);
  const [importing, setImporting] = useState(false);

  // Sample MTN Mobile Money SMS receipt template for quick 1-click test
  const sampleSms = `TxnID: MTN892178342 Date: 06/10/2026 Time: 10:15 From: John Baptist Tel: 256772123456 Amount: UGX 450,000
TxnID: MTN892178343 Date: 06/10/2026 Time: 11:30 From: Sarah Namubiru Tel: 256782654321 Amount: UGX 600,000
TxnID: MTN892178344 Date: 06/10/2026 Time: 14:00 From: Peter Mukasa Tel: 256701987654 Amount: UGX 1,000,000`;

  const handleParseSample = async () => {
    setFile(null);
    setParsing(true);
    try {
      const res = await api.parsePayments({ raw_text: sampleSms });
      setPreview(res.data.transactions || []);
      setFailedRows(res.data.failed_rows || []);
      showToast(`Detected ${res.data.count} sample receipt(s)! Review matching units below.`, 'success');
    } catch (err) {
      showToast(err.message || 'Failed to parse sample receipts', 'error');
    } finally {
      setParsing(false);
    }
  };

  const handleParse = async () => {
    if (!file) {
      showToast('Choose an Excel or Word file to parse', 'error');
      return;
    }

    setParsing(true);
    try {
      const formData = new FormData();
      formData.append('file', file);
      const res = await api.parsePayments(formData);

      setPreview(res.data.transactions || []);
      setFailedRows(res.data.failed_rows || []);
      showToast(`Detected ${res.data.count} receipt(s)! Review matching units below.`, 'success');
    } catch (err) {
      showToast(err.message || 'Failed to parse payments', 'error');
    } finally {
      setParsing(false);
    }
  };

  const handleUnitChange = (index, unitId) => {
    setPreview((prev) => {
      const updated = [...prev];
      updated[index] = {
        ...updated[index],
        matched_unit: unitId ? Number(unitId) : null,
      };
      return updated;
    });
  };

  const handleImport = async () => {
    if (preview.length === 0) return;
    setImporting(true);
    try {
      const res = await api.importPayments(preview);
      const failedCount = failedRows.length + (res.data.failed_count || 0);
      showToast(
        `Import summary: ${res.data.imported_count || 0} imported, ${res.data.duplicate_count || 0} duplicates, ${failedCount} failed.`,
        failedCount || res.data.duplicate_count ? 'info' : 'success'
      );
      setPreview([]);
      setFailedRows([]);
      setFile(null);
      if (onRefreshStats) onRefreshStats();
      // Jump to Confirmations queue
      setActiveTab('confirmations');
    } catch (err) {
      showToast(err.message || 'Failed to import payments', 'error');
    } finally {
      setImporting(false);
    }
  };

  const formatMoney = (val) => {
    return new Intl.NumberFormat('en-UG', {
      maximumFractionDigits: 0
    }).format(val || 0);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 28 }}>
      {/* Header */}
      <div className="glass-panel" style={{
        padding: '24px 28px',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        flexWrap: 'wrap',
        gap: 16
      }}>
        <div>
          <h1 style={{ fontSize: '1.35rem', display: 'flex', alignItems: 'center', gap: 10 }}>
            <FileSpreadsheet size={22} color="#6366f1" />
            <span>Import & Ingest Payment Receipts</span>
          </h1>
          <p style={{ fontSize: '0.8125rem', color: 'var(--text-secondary)' }}>
            Import Mobile Money receipts or upload bank spreadsheets (.xlsx) and Word tables (.docx)
          </p>
        </div>
        <button
          onClick={handleParseSample}
          disabled={parsing}
          className="btn btn-secondary btn-sm"
          title="Parse a sample MTN SMS receipt"
        >
          {parsing ? <RotateCw size={14} className="pulse" /> : <Sparkles size={14} color="#fbbf24" />}
          <span>Insert Sample MTN SMS</span>
        </button>
      </div>

      {/* Input Options Grid */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: 24 }}>
        {/* Document Upload */}
        <div className="glass-panel" style={{ padding: 24, display: 'flex', flexDirection: 'column' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
            <Upload size={18} color="#10b981" />
            <h2 style={{ fontSize: '1rem' }}>Upload Excel (.xlsx) or Word (.docx)</h2>
          </div>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: 12 }}>
            Upload files containing bank statements or receipt export tables.
          </p>

          <div style={{
            flex: 1,
            border: '2px dashed var(--border-medium)',
            borderRadius: 'var(--radius-lg)',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            padding: 24,
            background: 'rgba(255, 255, 255, 0.01)',
            marginBottom: 16
          }}>
            <FileText size={36} color="var(--text-muted)" style={{ marginBottom: 10 }} />
            <input
              type="file"
              accept=".xlsx,.docx"
              id="file-upload"
              style={{ display: 'none' }}
              onChange={(e) => {
                if (e.target.files?.[0]) setFile(e.target.files[0]);
              }}
            />
            <label htmlFor="file-upload" className="btn btn-secondary btn-sm" style={{ cursor: 'pointer', marginBottom: 6 }}>
              Choose File
            </label>
            <span style={{ fontSize: '0.8rem', color: file ? '#34d399' : 'var(--text-muted)' }}>
              {file ? file.name : 'Supported formats: .xlsx, .docx'}
            </span>
          </div>

          <button
            onClick={handleParse}
            disabled={parsing || !file}
            className="btn btn-emerald"
            style={{ alignSelf: 'flex-start' }}
          >
            {parsing ? <RotateCw size={15} className="pulse" /> : <Upload size={15} />}
            <span>Parse Uploaded File</span>
          </button>
        </div>
      </div>

      {/* Preview & Unit Matching Section */}
      {failedRows.length > 0 && (
        <div className="glass-panel" style={{ padding: 20 }}>
          <h2 style={{ fontSize: '1rem', marginBottom: 10, color: '#fbbf24' }}>
            Unreadable rows ({failedRows.length})
          </h2>
          <ul style={{ margin: 0, paddingLeft: 22, color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
            {failedRows.map((failure, index) => (
              <li key={`${failure.row}-${index}`}>
                Row {failure.row}: {failure.reason}
              </li>
            ))}
          </ul>
        </div>
      )}

      {preview.length > 0 && (
        <div className="glass-panel" style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 12
          }}>
            <div>
              <h2 style={{ fontSize: '1.15rem', display: 'flex', alignItems: 'center', gap: 8 }}>
                <CheckCircle2 size={18} color="#10b981" />
                <span>Extracted Receipts Preview ({preview.length})</span>
              </h2>
              <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Verify auto-matched units before adding to the manager allocation queue.
              </p>
            </div>

            <button
              onClick={handleImport}
              disabled={importing}
              className="btn btn-primary"
            >
              {importing ? <RotateCw size={15} className="pulse" /> : <ArrowRight size={15} />}
              <span>Import {preview.length} Receipts to Queue</span>
            </button>
          </div>

          <div style={{ overflowX: 'auto', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-subtle)' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.85rem' }}>
              <thead>
                <tr style={{ background: '#1e293b', borderBottom: '1px solid var(--border-subtle)' }}>
                  <th style={{ padding: '12px 16px', color: '#cbd5e1' }}>Id</th>
                  <th style={{ padding: '12px 16px', color: '#cbd5e1' }}>Date</th>
                  <th style={{ padding: '12px 16px', color: '#cbd5e1' }}>From handler name</th>
                  <th style={{ padding: '12px 16px', color: '#cbd5e1' }}>To handler name</th>
                  <th style={{ padding: '12px 16px', color: '#cbd5e1', textAlign: 'right' }}>Amount</th>
                  <th style={{ padding: '12px 16px', color: '#cbd5e1', textAlign: 'right' }}>Balance</th>
                  <th style={{ padding: '12px 16px', color: '#cbd5e1', width: 220 }}>Matched Unit</th>
                </tr>
              </thead>
              <tbody>
                {preview.map((item, idx) => {
                  const currentSelected = item.matched_unit ?? item.suggested_unit_id ?? '';
                  return (
                    <tr key={idx} style={{ borderBottom: '1px solid var(--border-subtle)' }}>
                      <td style={{ padding: '12px 16px', fontWeight: 600, fontFamily: 'var(--font-mono)' }}>
                        {item.transaction_id || `Txn #${idx + 1}`}
                      </td>
                      <td style={{ padding: '12px 16px', color: 'var(--text-secondary)' }}>
                        {item.payment_date || '—'} {item.payment_time ? `@ ${item.payment_time}` : ''}
                      </td>
                      <td style={{ padding: '12px 16px', fontWeight: 600, color: '#ffffff' }}>
                        {item.sender_name || '—'}
                      </td>
                      <td style={{ padding: '12px 16px', fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>
                        {item.recipient_name || '—'}
                      </td>
                      <td style={{ padding: '12px 16px', textAlign: 'right', fontWeight: 700, color: '#34d399', fontFamily: 'var(--font-mono)' }}>
                        UGX {formatMoney(item.amount)}
                      </td>
                      <td style={{ padding: '12px 16px', textAlign: 'right', color: 'var(--text-secondary)', fontFamily: 'var(--font-mono)' }}>
                        {item.balance == null ? '—' : `UGX ${formatMoney(item.balance)}`}
                      </td>
                      <td style={{ padding: '12px 16px' }}>
                        <select
                          value={currentSelected}
                          onChange={(e) => handleUnitChange(idx, e.target.value)}
                          className="form-select"
                          style={{ fontSize: '0.8rem', padding: '6px 10px' }}
                        >
                          <option value="">Select Unit...</option>
                          {units.map((u) => (
                            <option key={u.id} value={u.id}>
                              {u.unit_id} ({u.tenant_name || 'Vacant'}) - {formatMoney(u.monthly_rate)}
                            </option>
                          ))}
                        </select>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
