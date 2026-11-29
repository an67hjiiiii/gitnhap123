import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, ArrowRight, Check, Database, Eye, EyeOff, KeyRound, Lock, Mail } from 'lucide-react';
import { AuthBrandSide } from '../components/auth/AuthBrandSide';
import { AuthPageFrame, AuthTabs } from '../components/auth/AuthPageFrame';
import { completePasswordReset, requestPasswordReset } from '../services/api';

type Step = 'request' | 'confirm' | 'done';

export const ForgotPasswordPage: React.FC = () => {
  const [step, setStep] = useState<Step>('request');
  const [identifier, setIdentifier] = useState('');
  const [resetCode, setResetCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const handleRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    const id = identifier.trim();
    if (!id) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await requestPasswordReset(id);
      setNotice(res.message);
      setStep('confirm');
    } catch (err: any) {
      setError(err?.message || 'Không gửi được yêu cầu khôi phục mật khẩu.');
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (newPassword.length < 8) {
      setError('Mật khẩu mới phải có ít nhất 8 ký tự.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('Mật khẩu xác nhận chưa khớp.');
      return;
    }
    setBusy(true);
    try {
      const res = await completePasswordReset({
        identifier: identifier.trim(),
        reset_code: resetCode.trim(),
        new_password: newPassword,
      });
      setNotice(res.message);
      setStep('done');
    } catch (err: any) {
      setError(err?.message || 'Không đặt lại được mật khẩu. Vui lòng kiểm tra mã khôi phục.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthPageFrame mode="recovery">
      <AuthBrandSide quote="Khôi phục quyền truy cập vào không gian làm việc của bạn." />

      <div className="auth-form-panel">
        <AuthTabs active="recovery" />

        <div className="max-w-md w-full mx-auto my-auto py-8 space-y-6">
          <div className="space-y-1.5">
            <h1 tabIndex={-1} className="text-2xl font-bold tracking-tight text-slate-900">
              Khôi phục quyền truy cập
            </h1>
            <p className="text-xs sm:text-sm text-slate-500">
              Gửi yêu cầu khôi phục và nhập mã xác nhận một lần để đặt lại mật khẩu mới.
            </p>
          </div>

          <div className="flex gap-2 rounded-xl bg-slate-100 p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => { setStep('request'); setError(''); }}
              className={`flex-1 rounded-lg py-2 px-3 transition-all cursor-pointer ${
                step === 'request' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              1. Gửi yêu cầu
            </button>
            <button
              type="button"
              onClick={() => { setStep('confirm'); setError(''); }}
              className={`flex-1 rounded-lg py-2 px-3 transition-all cursor-pointer ${
                step !== 'request' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              2. Nhập mã khôi phục
            </button>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2" role="alert">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-red-600" />
              <span>{error}</span>
            </div>
          )}

          {notice && step !== 'done' && (
            <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 space-y-1" role="status">
              <div className="flex items-center gap-1.5 font-semibold text-emerald-950">
                <Check className="w-4 h-4 text-emerald-600" />
                <span>Đã ghi nhận yêu cầu</span>
              </div>
              <p className="leading-relaxed">{notice}</p>
            </div>
          )}

          {step === 'request' && (
            <form onSubmit={handleRequest} className="space-y-4">
              <div className="space-y-1.5">
                <label htmlFor="recovery-input" className="text-xs font-semibold text-slate-700">
                  Email hoặc Tên đăng nhập
                </label>
                <div className="relative rounded-xl border border-slate-300 focus-within:border-indigo-600 focus-within:ring-2 focus-within:ring-indigo-100 bg-white transition-all shadow-2xs">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <Mail className="w-4 h-4" />
                  </div>
                  <input
                    id="recovery-input"
                    type="text"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    placeholder="ví dụ: minhanh hoặc minhanh@congty.vn"
                    required
                    className="w-full pl-10 pr-4 py-2.5 text-sm text-slate-900 placeholder-slate-400 outline-none rounded-xl"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={busy || !identifier.trim()}
                className="w-full py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold flex items-center justify-center gap-2 shadow-xs transition-all cursor-pointer"
              >
                <KeyRound className="w-4 h-4" />
                <span>{busy ? 'Đang gửi yêu cầu…' : 'Gửi yêu cầu khôi phục'}</span>
              </button>
            </form>
          )}

          {step === 'confirm' && (
            <form onSubmit={handleConfirm} className="space-y-4">
              <div className="space-y-1.5">
                <label htmlFor="recovery-id-confirm" className="text-xs font-semibold text-slate-700">
                  Email hoặc Tên đăng nhập
                </label>
                <input
                  id="recovery-id-confirm"
                  type="text"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="minhanh@congty.vn"
                  required
                  className="w-full px-3.5 py-2.5 text-sm text-slate-900 border border-slate-300 rounded-xl focus:border-indigo-600 focus:ring-2 focus:ring-indigo-100 outline-none bg-white"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="recovery-code" className="text-xs font-semibold text-slate-700">
                  Mã khôi phục một lần
                </label>
                <div className="relative rounded-xl border border-slate-300 focus-within:border-indigo-600 focus-within:ring-2 focus-within:ring-indigo-100 bg-white transition-all shadow-2xs">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <KeyRound className="w-4 h-4" />
                  </div>
                  <input
                    id="recovery-code"
                    type="text"
                    value={resetCode}
                    onChange={(e) => setResetCode(e.target.value)}
                    placeholder="XXXXX-XXXXX"
                    required
                    autoComplete="one-time-code"
                    className="w-full pl-10 pr-4 py-2.5 text-sm font-mono uppercase text-slate-900 placeholder-slate-400 outline-none rounded-xl"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="recovery-new-pw" className="text-xs font-semibold text-slate-700">
                  Mật khẩu mới (tối thiểu 8 ký tự)
                </label>
                <div className="relative rounded-xl border border-slate-300 focus-within:border-indigo-600 focus-within:ring-2 focus-within:ring-indigo-100 bg-white transition-all shadow-2xs">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <Lock className="w-4 h-4" />
                  </div>
                  <input
                    id="recovery-new-pw"
                    type={showPassword ? 'text' : 'password'}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    minLength={8}
                    required
                    autoComplete="new-password"
                    className="w-full pl-10 pr-10 py-2.5 text-sm text-slate-900 outline-none rounded-xl"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                    className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-400 hover:text-slate-600 cursor-pointer"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="recovery-confirm-pw" className="text-xs font-semibold text-slate-700">
                  Xác nhận mật khẩu mới
                </label>
                <input
                  id="recovery-confirm-pw"
                  type={showPassword ? 'text' : 'password'}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  minLength={8}
                  required
                  autoComplete="new-password"
                  className="w-full px-3.5 py-2.5 text-sm text-slate-900 border border-slate-300 rounded-xl focus:border-indigo-600 focus:ring-2 focus:ring-indigo-100 outline-none bg-white"
                />
              </div>

              <button
                type="submit"
                disabled={busy || !identifier.trim() || !resetCode.trim() || !newPassword}
                className="w-full py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold flex items-center justify-center gap-2 shadow-xs transition-all cursor-pointer"
              >
                <Check className="w-4 h-4" />
                <span>{busy ? 'Đang cập nhật mật khẩu…' : 'Đặt lại mật khẩu'}</span>
              </button>
            </form>
          )}

          {step === 'done' && (
            <div className="p-4 rounded-2xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 space-y-3">
              <div className="flex items-center gap-2 font-bold text-sm text-emerald-950">
                <Check className="w-4 h-4 text-emerald-600" />
                <span>Đã đặt lại mật khẩu thành công</span>
              </div>
              <p className="leading-relaxed">{notice}</p>
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold px-4 py-2 text-xs"
              >
                <span>Đăng nhập ngay</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          )}

          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-600 space-y-2">
            <div className="flex items-center gap-1.5 font-bold text-slate-800">
              <Database className="w-3.5 h-3.5 text-indigo-600" />
              <span>Quy trình Khôi phục Nội bộ (On-Premise):</span>
            </div>
            <p className="leading-relaxed text-[11px] text-slate-500">
              Sau khi gửi yêu cầu, quản trị viên sẽ kiểm tra danh sách chờ trong mục Quản lý người dùng và cấp mã khôi phục có hiệu lực 30 phút (dùng một lần).
            </p>
          </div>
        </div>

        <div className="pt-4 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-400 font-mono">
          <span>Hỗ trợ: quản trị viên hệ thống của bạn</span>
          <span>OrchestrIQ Studio</span>
        </div>
      </div>
    </AuthPageFrame>
  );
};
