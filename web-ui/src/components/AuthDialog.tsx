import {useState} from 'react';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {VStack, HStack} from '@astryxdesign/core/Layout';
import {TabList, Tab} from '@astryxdesign/core/TabList';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Button} from '@astryxdesign/core/Button';
import {Banner} from '@astryxdesign/core/Banner';
import {Divider} from '@astryxdesign/core/Divider';
import {Text} from '@astryxdesign/core/Text';
import {loginAccount, registerAccount} from '../api';
import type {AuthUser} from '../types';

interface AuthDialogProps {
  isOpen: boolean;
  subtitle?: string;
  googleEnabled: boolean;
  kakaoEnabled: boolean;
  pendingInviteToken?: string | null;
  onOpenChange: (open: boolean) => void;
  onAuthenticated: (user: AuthUser) => Promise<void>;
}

export function AuthDialog({
  isOpen,
  subtitle,
  googleEnabled,
  kakaoEnabled,
  pendingInviteToken,
  onOpenChange,
  onAuthenticated,
}: AuthDialogProps) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async () => {
    setErrorMsg('');
    if (!email.trim() || !password) {
      setErrorMsg('이메일/아이디와 비밀번호를 입력해 주세요.');
      return;
    }
    setIsSubmitting(true);
    try {
      const res =
        mode === 'login'
          ? await loginAccount({email: email.trim(), password})
          : await registerAccount({
              email: email.trim(),
              password,
              display_name: displayName.trim(),
            });
      setPassword('');
      await onAuthenticated(res.user);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleKakaoLogin = () => {
    const query = pendingInviteToken
      ? `?join=${encodeURIComponent(pendingInviteToken)}`
      : '';
    window.location.href = `/api/auth/kakao/login${query}`;
  };

  const handleGoogleLogin = () => {
    const query = pendingInviteToken
      ? `?join=${encodeURIComponent(pendingInviteToken)}`
      : '';
    window.location.href = `/api/auth/google/login${query}`;
  };

  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      purpose="form"
      width={420}
      padding={4}>
      <VStack gap={4}>
        <DialogHeader
          title="모이미 계정 로그인"
          subtitle={
            subtitle ??
            '로그인하면 초대받은 사람만 볼 수 있는 비공개 모임방을 만들 수 있습니다.'
          }
          onOpenChange={onOpenChange}
        />

        <TabList
          value={mode}
          onChange={v => {
            setMode(v as 'login' | 'register');
            setErrorMsg('');
          }}
          size="sm"
          layout="fill">
          <Tab value="login" label="로그인" />
          <Tab value="register" label="간편 가입" />
        </TabList>

        {errorMsg && (
          <Banner
            status="error"
            title={errorMsg}
            collapsible={false}
          />
        )}

        <VStack gap={3}>
          <TextInput
            label="이메일 또는 아이디"
            type="text"
            width="100%"
            value={email}
            placeholder="예: jeonghyun@moimi.kr"
            isRequired
            onChange={setEmail}
          />
          {mode === 'register' && (
            <TextInput
              label="채팅방 닉네임"
              type="text"
              width="100%"
              value={displayName}
              placeholder="예: 김정현"
              onChange={setDisplayName}
            />
          )}
          <TextInput
            label="비밀번호 (4자 이상)"
            type="password"
            width="100%"
            value={password}
            isRequired
            onEnter={() => void handleSubmit()}
            onChange={setPassword}
          />
        </VStack>

        <HStack gap={2} hAlign="end">
          <Button
            label="취소"
            variant="ghost"
            isDisabled={isSubmitting}
            onClick={() => onOpenChange(false)}
          />
          <Button
            label={mode === 'login' ? '로그인' : '가입하고 시작하기'}
            variant="primary"
            isLoading={isSubmitting}
            onClick={() => void handleSubmit()}
          />
        </HStack>

        {(kakaoEnabled || googleEnabled) && (
          <>
            <Divider />
            <VStack gap={2}>
              {kakaoEnabled && (
                <Button
                  label="카카오로 계속하기"
                  variant="secondary"
                  width="100%"
                  onClick={handleKakaoLogin}
                />
              )}
              {googleEnabled && (
                <Button
                  label="Google 계정으로 계속하기"
                  variant="secondary"
                  width="100%"
                  onClick={handleGoogleLogin}
                />
              )}
            </VStack>
          </>
        )}

        <Text type="supporting" color="secondary">
          공개 데모 방(s01~s06)은 로그인 없이도 바로 체험할 수 있습니다.
        </Text>
      </VStack>
    </Dialog>
  );
}
