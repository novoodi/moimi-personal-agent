import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {VStack, HStack, StackItem} from '@astryxdesign/core/Layout';
import {TextInput} from '@astryxdesign/core/TextInput';
import {TextArea} from '@astryxdesign/core/TextArea';
import {Selector} from '@astryxdesign/core/Selector';
import {Button} from '@astryxdesign/core/Button';
import {Icon} from '@astryxdesign/core/Icon';
import {CalendarDaysIcon} from '@heroicons/react/24/outline';
import type {AuthUser, ProfileVariant, TransportMode} from '../types';

interface ProfileSettingsDialogProps {
  isOpen: boolean;
  authUser: AuthUser | null;
  displayNameInput: string;
  prefsText: string;
  maxTravelMinutes: string;
  transportMode: TransportMode;
  profileVariant: ProfileVariant;
  hasProfileB: boolean;
  fixedScheduleCount: number;
  hasActiveRoom: boolean;
  isSaving: boolean;
  onOpenChange: (open: boolean) => void;
  onDisplayNameChange: (value: string) => void;
  onPrefsTextChange: (value: string) => void;
  onMaxTravelChange: (value: string) => void;
  onTransportModeChange: (mode: TransportMode) => void;
  onProfileVariantChange: (variant: ProfileVariant) => void;
  onOpenFixedSchedule: () => void;
  onSave: () => Promise<void>;
}

const PROFILE_OPTIONS = [
  {value: 'default', label: '기본 프로필'},
  {value: 'profile_b', label: '프로필 B (자차 · 주차 필수)'},
];

const TRANSPORT_OPTIONS = [
  {value: 'transit', label: '대중교통'},
  {value: 'car', label: '자차'},
  {value: 'walk', label: '도보'},
];

export function ProfileSettingsDialog({
  isOpen,
  authUser,
  displayNameInput,
  prefsText,
  maxTravelMinutes,
  transportMode,
  profileVariant,
  hasProfileB,
  fixedScheduleCount,
  hasActiveRoom,
  isSaving,
  onOpenChange,
  onDisplayNameChange,
  onPrefsTextChange,
  onMaxTravelChange,
  onTransportModeChange,
  onProfileVariantChange,
  onOpenFixedSchedule,
  onSave,
}: ProfileSettingsDialogProps) {
  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      purpose="form"
      width={460}
      padding={4}>
      <VStack gap={4}>
        <DialogHeader
          title="내 프로필 · 모임 취향"
          subtitle="모이미 AI가 약속 장소를 추천할 때 반영하는 개인 설정입니다."
          onOpenChange={onOpenChange}
        />

        <VStack gap={3}>
          {authUser && (
            <TextInput
              label="채팅방 닉네임"
              width="100%"
              value={displayNameInput}
              placeholder="예: 정현"
              onChange={onDisplayNameChange}
            />
          )}

          {hasProfileB && (
            <Selector
              label="데모 프로필 프리셋"
              width="100%"
              options={PROFILE_OPTIONS}
              value={profileVariant}
              description="s06 개인화 비교 데모용 프리셋입니다."
              onChange={val => onProfileVariantChange(val as ProfileVariant)}
            />
          )}

          <TextArea
            label="선호 / 불호 취향 (줄바꿈 구분)"
            width="100%"
            rows={3}
            value={prefsText}
            placeholder={'예: 좋아요: 조용한 실내\n싫어요: 웨이팅 긴 곳'}
            onChange={onPrefsTextChange}
          />

          <HStack gap={2} width="100%">
            <StackItem size="fill">
              <TextInput
                label="이동 상한(분)"
                width="100%"
                inputMode="numeric"
                value={maxTravelMinutes}
                onChange={onMaxTravelChange}
              />
            </StackItem>
            <StackItem size="fill">
              <Selector
                label="이동수단"
                width="100%"
                options={TRANSPORT_OPTIONS}
                value={transportMode}
                onChange={val => onTransportModeChange(val as TransportMode)}
              />
            </StackItem>
          </HStack>

          <HStack gap={2} vAlign="center" width="100%">
            <Button
              label={`고정 일정 관리 (${fixedScheduleCount})`}
              variant="secondary"
              size="sm"
              width="100%"
              icon={<Icon icon={CalendarDaysIcon} size="sm" />}
              isDisabled={!hasActiveRoom}
              onClick={() => {
                onOpenChange(false);
                onOpenFixedSchedule();
              }}
            />
          </HStack>
        </VStack>

        <HStack gap={2} hAlign="end">
          <Button
            label="취소"
            variant="ghost"
            isDisabled={isSaving}
            onClick={() => onOpenChange(false)}
          />
          <Button
            label="저장하기"
            variant="primary"
            isLoading={isSaving}
            isDisabled={!hasActiveRoom && !authUser}
            onClick={() => void onSave()}
          />
        </HStack>
      </VStack>
    </Dialog>
  );
}
