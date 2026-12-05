// Mẫu #473 (Lucian Labs, MIT License): Mời thành viên bằng chip email -> avatar bay vòng cung parabol lên hàng thành viên.
// Đã tối ưu: hàng avatar luôn xếp ngang gọn, tránh trùng màu đứng cạnh nhau, tách nút Tạo mã/link xuống dải phụ.
import React, { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, Eye, KeyRound, Link2, PenLine, UserPlus, X } from 'lucide-react';
import { MemberLevel, OrgDetail, OrgInvite, orgTerms } from '../../services/api';
import '../../styles/ux-widgets.css';

const LEVELS: MemberLevel[] = ['STAFF', 'MANAGER', 'EXECUTIVE'];
const MAX_AVATARS = 5;

function hashEmail(s: string): number {
  let h = 7;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}

function initialChar(text: string): string {
  const words = (text || '').trim().split(/\s+/).filter(w => /^\p{L}|^\d/u.test(w));
  return words.length ? words[words.length - 1][0].toUpperCase() : (text.trim()[0] || '?').toUpperCase();
}

interface OrgInviteCardProps {
  space: OrgDetail;
  invites: OrgInvite[];
  busy: boolean;
  depName: Record<string, string>;
  onEmail: (email: string, level: MemberLevel, dep: string | null) => Promise<void> | void;
  onToken: (kind: 'LINK' | 'CODE') => void;
  onRevoke: (id: string) => void;
}

interface ChipItem {
  id: string;
  email: string;
  bump?: boolean;
  going?: boolean;
}

interface StackAvatar {
  key: string;
  label: string;
  title?: string;
  colorIdx: number;
  isNew?: boolean;
  showBadge?: boolean;
}

export const OrgInviteCard: React.FC<OrgInviteCardProps> = ({
  space,
  invites,
  busy,
  depName,
  onEmail,
  onToken,
  onRevoke,
}) => {
  const exec = space.me.level === 'EXECUTIVE';
  const only = space.departments.length === 1 ? space.departments[0].department_id : null;
  const [chips, setChips] = useState<ChipItem[]>([]);
  const [draft, setDraft] = useState('');
  const [err, setErr] = useState('');
  const [fieldBad, setFieldBad] = useState(false);
  const [level, setLevel] = useState<MemberLevel>('STAFF');
  const [dep, setDep] = useState<string | null>(exec ? space.departments[0]?.department_id ?? null : space.me.department_id);
  const [sending, setSending] = useState(false);
  const [sentOk, setSentOk] = useState(false);
  const [landedAvatars, setLandedAvatars] = useState<StackAvatar[]>([]);

  const rootRef = useRef<HTMLElement>(null);
  const fieldRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const stackRef = useRef<HTMLDivElement>(null);
  const chipAvRefs = useRef<Record<string, HTMLSpanElement | null>>({});

  const unit = only ?? dep;
  const noUnit = level !== 'EXECUTIVE' && !space.departments.length;
  const live = invites.filter(i => !i.revoked);
  const t = orgTerms(space);

  const activeMembers = space.members.filter(m => m.status === 'ACTIVE');
  const rawAvatars: StackAvatar[] = [
    ...activeMembers.map(m => ({
      key: m.user_id,
      label: initialChar(m.display_name || m.email || '?'),
      title: m.display_name || m.email || '',
      colorIdx: hashEmail(m.email || m.display_name || m.user_id) % 6,
    })),
    ...landedAvatars,
  ];
  // Bảo đảm 2 avatar đứng cạnh nhau không trùng màu
  const allAvatars: StackAvatar[] = rawAvatars.map((av, idx) => {
    if (idx === 0) return av;
    const prevColor = rawAvatars[idx - 1].colorIdx;
    const nextColor = av.colorIdx === prevColor ? (av.colorIdx + 1) % 6 : av.colorIdx;
    rawAvatars[idx].colorIdx = nextColor;
    return { ...av, colorIdx: nextColor };
  });

  const hiddenCount = Math.max(0, allAvatars.length - MAX_AVATARS);
  const visibleAvatars = allAvatars.slice(-MAX_AVATARS);

  useEffect(() => {
    setFieldBad(false);
  }, [draft]);

  const animateFieldResize = (mutate: () => void) => {
    const el = fieldRef.current;
    const h0 = el?.offsetHeight ?? 0;
    mutate();
    window.requestAnimationFrame(() => {
      if (!el) return;
      const h1 = el.offsetHeight;
      const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
      if (h0 && h1 && h0 !== h1 && !reduced && el.animate) {
        el.animate([{ height: `${h0}px` }, { height: `${h1}px` }], {
          duration: 360,
          easing: 'cubic-bezier(0.3, 1.3, 0.5, 1)',
        });
      }
    });
  };

  const commitRaw = (raw: string, listSoFar = chips): { nextList: ChipItem[]; ok: boolean } => {
    const parts = raw
      .split(/[\s,;]+/)
      .map(s => s.trim())
      .filter(Boolean);
    let ok = true;
    const next = [...listSoFar];

    for (const email of parts) {
      if (!/^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(email)) {
        ok = false;
        continue;
      }
      const dupIdx = next.findIndex(c => c.email.toLowerCase() === email.toLowerCase());
      if (dupIdx >= 0) {
        setErr('Email này đã có trong danh sách chờ gửi.');
        const dupId = next[dupIdx].id;
        setChips(prev => prev.map(c => (c.id === dupId ? { ...c, bump: true } : c)));
        window.setTimeout(() => {
          setChips(prev => prev.map(c => (c.id === dupId ? { ...c, bump: false } : c)));
        }, 460);
        continue;
      }
      next.push({ id: `${email}-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`, email });
    }

    if (!ok) {
      setErr('Địa chỉ email chưa đúng định dạng.');
      setFieldBad(false);
      window.requestAnimationFrame(() => setFieldBad(true));
      return { nextList: next, ok: false };
    }

    setErr('');
    if (next.length !== listSoFar.length) {
      animateFieldResize(() => setChips(next));
    }
    return { nextList: next, ok: true };
  };

  const removeChip = (id: string) => {
    animateFieldResize(() => setChips(prev => prev.filter(c => c.id !== id)));
    inputRef.current?.focus();
  };

  const flyChipToStack = (chip: ChipItem, colorIdx: number, isLast: boolean) => {
    const avEl = chipAvRefs.current[chip.id];
    const stackEl = stackRef.current;
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (!avEl || !stackEl || reduced || !avEl.animate) {
      setLandedAvatars(prev => [
        ...prev,
        { key: chip.id, label: chip.email[0].toUpperCase(), title: chip.email, colorIdx, isNew: true, showBadge: isLast },
      ]);
      return;
    }

    const ar = avEl.getBoundingClientRect();
    const sr = stackEl.getBoundingClientRect();
    const targetX = sr.left + 2;
    const targetY = sr.top + sr.height / 2 - ar.height / 2;

    const fly = document.createElement('span');
    fly.className = `ux-inv-av c${colorIdx} ux-inv-fly`;
    fly.textContent = chip.email[0].toUpperCase();
    fly.style.left = `${ar.left}px`;
    fly.style.top = `${ar.top}px`;
    fly.style.width = `${ar.width}px`;
    fly.style.height = `${ar.height}px`;
    document.body.appendChild(fly);

    const dx = targetX - ar.left;
    const dy = targetY - ar.top;
    const anim = fly.animate(
      [
        { transform: 'translate(0, 0) scale(1)' },
        { transform: 'translate(0, 2px) scale(0.9)', offset: 0.18 },
        { transform: `translate(${dx * 0.55}px, ${dy * 0.55 - 30}px) scale(1.16)`, offset: 0.62 },
        { transform: `translate(${dx}px, ${dy}px) scale(1.22)` },
      ],
      { duration: 660, easing: 'cubic-bezier(0.45, 0.05, 0.35, 1)', fill: 'forwards' },
    );
    anim.onfinish = () => {
      fly.remove();
      setLandedAvatars(prev => [
        ...prev,
        { key: chip.id, label: chip.email[0].toUpperCase(), title: chip.email, colorIdx, isNew: true, showBadge: isLast },
      ]);
    };
  };

  const handleSend = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (sending || busy) return;

    let queue = chips;
    if (draft.trim()) {
      const res = commitRaw(draft, chips);
      if (!res.ok) return;
      queue = res.nextList;
      setDraft('');
    }
    if (!queue.length) {
      inputRef.current?.focus();
      return;
    }

    setSending(true);
    setErr('');
    const sentList: ChipItem[] = [];
    const failedList: ChipItem[] = [];
    const targetDep = level === 'EXECUTIVE' ? null : unit;

    for (let i = 0; i < queue.length; i++) {
      const item = queue[i];
      try {
        await onEmail(item.email, level, targetDep);
        sentList.push(item);
      } catch (error: any) {
        failedList.push(item);
        setErr(error?.message || `Không gửi được lời mời tới ${item.email}.`);
      }
    }

    if (sentList.length > 0) {
      const sentIds = new Set(sentList.map(c => c.id));
      setChips(prev => prev.map(c => (sentIds.has(c.id) ? { ...c, going: true } : c)));
      sentList.forEach((chip, idx) => {
        const colorIdx = hashEmail(chip.email.toLowerCase()) % 6;
        window.setTimeout(() => {
          flyChipToStack(chip, colorIdx, idx === sentList.length - 1);
        }, idx * 100 + 30);
      });

      window.setTimeout(() => {
        animateFieldResize(() => setChips(failedList));
        setSentOk(true);
        window.setTimeout(() => setSentOk(false), 1800);
      }, sentList.length * 100 + 360);
    }

    setSending(false);
  };

  const canSubmit = !busy && !sending && (chips.length > 0 || !!draft.trim()) && !(level !== 'EXECUTIVE' && !unit);

  return (
    <section className="dz-card ux-inv" ref={rootRef}>
      <header className="ux-inv-hd">
        <h3>
          <UserPlus size={16} />
          Mời bằng email
        </h3>
        <div className="ux-inv-members">
          <div className="ux-inv-stack" ref={stackRef} role="list" aria-label="Thành viên hiện tại">
            {hiddenCount > 0 && (
              <span role="listitem" className="ux-inv-more" title={`Còn ${hiddenCount} thành viên khác`}>
                +{hiddenCount}
              </span>
            )}
            {visibleAvatars.map(av => (
              <span
                key={av.key}
                role="listitem"
                className={`ux-inv-av c${av.colorIdx}${av.isNew ? ' is-new' : ''}`}
                title={av.title || av.label}
              >
                {av.label}
                {av.showBadge && (
                  <i className="ux-inv-ok" aria-hidden="true">
                    <Check size={9} strokeWidth={3.2} />
                  </i>
                )}
              </span>
            ))}
          </div>
          <span className="ux-inv-count">{allAvatars.length} thành viên</span>
        </div>
      </header>

      <form onSubmit={e => void handleSend(e)}>
        <div
          ref={fieldRef}
          className={`ux-inv-field${fieldBad ? ' is-bad' : ''}`}
          onPointerDown={e => {
            if (e.target === fieldRef.current) {
              e.preventDefault();
              inputRef.current?.focus();
            }
          }}
        >
          {chips.map(ch => {
            const colorIdx = hashEmail(ch.email.toLowerCase()) % 6;
            return (
              <span
                key={ch.id}
                className={`ux-inv-chip${ch.bump ? ' is-bump' : ''}${ch.going ? ' is-go' : ''}`}
                title={ch.email}
              >
                <span
                  ref={node => {
                    chipAvRefs.current[ch.id] = node;
                  }}
                  className={`ux-inv-av c${colorIdx}`}
                  aria-hidden="true"
                >
                  {ch.email[0].toUpperCase()}
                </span>
                <span className="ux-inv-em">{ch.email}</span>
                <button
                  type="button"
                  className="ux-inv-x"
                  aria-label={`Bỏ ${ch.email}`}
                  onClick={() => removeChip(ch.id)}
                >
                  <X size={11} strokeWidth={2.5} />
                </button>
              </span>
            );
          })}
          <input
            ref={inputRef}
            className="ux-inv-in"
            type="text"
            inputMode="email"
            autoComplete="off"
            spellCheck={false}
            aria-label="Email tài khoản đã đăng ký"
            placeholder={chips.length ? '' : 'Nhập email (nhấn Enter hoặc dấu phẩy để thêm nhiều)…'}
            value={draft}
            onChange={e => {
              const val = e.target.value;
              setErr('');
              if (/[\s,;]/.test(val)) {
                const tail = /[\s,;]$/.test(val) ? '' : val.split(/[\s,;]+/).pop() || '';
                const head = tail ? val.slice(0, val.length - tail.length) : val;
                const res = commitRaw(head, chips);
                if (res.ok) {
                  setDraft(tail);
                  return;
                }
              }
              setDraft(val);
            }}
            onKeyDown={e => {
              if (e.nativeEvent.isComposing) return;
              if (e.key === 'Enter' || e.key === ',' || (e.key === 'Tab' && draft.trim())) {
                if (!draft.trim()) {
                  if (e.key === 'Enter' && chips.length) {
                    e.preventDefault();
                    void handleSend();
                  }
                  return;
                }
                e.preventDefault();
                if (commitRaw(draft, chips).ok) setDraft('');
              } else if (e.key === 'Backspace' && !draft && chips.length) {
                removeChip(chips[chips.length - 1].id);
              }
            }}
            onBlur={() => {
              if (draft.trim() && /@/.test(draft)) {
                if (commitRaw(draft, chips).ok) setDraft('');
              }
            }}
          />
        </div>
        {err && (
          <p className="ux-inv-err" role="alert">
            {err}
          </p>
        )}
        {noUnit && (
          <p className="is-muted og-small" style={{ marginTop: 8 }}>
            Thêm ít nhất một {t.unit} ở phần bên dưới trước khi mời thành viên.
          </p>
        )}

        <div className="ux-inv-ft">
          <div className="ux-inv-ctrls">
            <div className="ux-inv-rl">
              <span className="ux-inv-ri" aria-hidden="true">
                {level === 'STAFF' ? <Eye size={14} /> : <PenLine size={14} />}
              </span>
              <select
                value={level}
                disabled={!exec}
                aria-label="Cấp bậc"
                onChange={e => setLevel(e.target.value as MemberLevel)}
              >
                {(exec ? LEVELS : ['STAFF' as MemberLevel]).map(l => (
                  <option key={l} value={l}>
                    {t.level[l]}
                  </option>
                ))}
              </select>
              <ChevronDown size={13} className="ux-inv-cv" aria-hidden="true" />
            </div>

            {level !== 'EXECUTIVE' && !only && (
              <div className="ux-inv-rl">
                <select
                  value={dep ?? ''}
                  disabled={!exec}
                  style={{ paddingLeft: 12 }}
                  aria-label={t.Unit}
                  onChange={e => setDep(e.target.value || null)}
                >
                  {!dep && <option value="">Chọn {t.unit}</option>}
                  {space.departments.map(d => (
                    <option key={d.department_id} value={d.department_id}>
                      {d.name}
                    </option>
                  ))}
                </select>
                <ChevronDown size={13} className="ux-inv-cv" aria-hidden="true" />
              </div>
            )}
          </div>

          <button type="submit" className={`ux-inv-go${sentOk ? ' is-ok' : ''}`} disabled={!canSubmit && !sentOk}>
            <span>
              <UserPlus size={14} />
              {sending ? 'Đang gửi…' : 'Gửi lời mời'}
            </span>
            <span aria-hidden={!sentOk}>
              <Check size={14} strokeWidth={2.8} />
              Đã gửi
            </span>
          </button>
        </div>
      </form>

      <div className="ux-inv-quick">
        <span>Hoặc mời nhanh:</span>
        <div className="og-inline">
          <button type="button" className="btn btn-ghost is-sm" disabled={busy} onClick={() => onToken('CODE')}>
            <KeyRound size={14} />
            Tạo mã mời
          </button>
          <button type="button" className="btn btn-ghost is-sm" disabled={busy} onClick={() => onToken('LINK')}>
            <Link2 size={14} />
            Tạo link mời
          </button>
        </div>
      </div>

      {live.length > 0 && <p className="og-sub">Lời mời đang hiệu lực ({live.length})</p>}
      {live.length > 0 && (
        <ul className="og-list og-compact">
          {live.map(i => (
            <li key={i.invite_id}>
              <span className="og-li-main">
                <b>{i.kind === 'USER' ? i.invitee : i.kind === 'CODE' ? 'Mã mời' : 'Link mời'}</b>
                <small>
                  {i.kind === 'USER'
                    ? `${t.level[i.level]}${i.department_id ? ` · ${depName[i.department_id] ?? ''}` : ''}`
                    : `Đã dùng ${i.use_count}/${i.max_uses ?? '∞'}`}
                  {i.expires_at ? ` · hết hạn ${new Date(i.expires_at).toLocaleDateString('vi-VN')}` : ''}
                </small>
              </span>
              <span className="og-li-acts">
                <button type="button" className="btn btn-ghost is-sm" disabled={busy} onClick={() => onRevoke(i.invite_id)}>
                  Thu hồi
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
