import type {CSSProperties} from 'react';
import {VStack, HStack, StackItem} from '@astryxdesign/core/Layout';
import {Section} from '@astryxdesign/core/Section';
import {List, ListItem} from '@astryxdesign/core/List';
import {Avatar} from '@astryxdesign/core/Avatar';
import {Token} from '@astryxdesign/core/Token';
import {Text, Heading} from '@astryxdesign/core/Text';
import {Button} from '@astryxdesign/core/Button';
import {Divider} from '@astryxdesign/core/Divider';
import {Selector} from '@astryxdesign/core/Selector';
import {TextArea} from '@astryxdesign/core/TextArea';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Icon} from '@astryxdesign/core/Icon';
import {
  ArrowsRightLeftIcon,
  PlusIcon,
  CalendarDaysIcon,
  BookmarkIcon,
} from '@heroicons/react/24/outline';
import type {
  ProfileVariant,
  ScenarioItem,
  TransportMode,
} from '../types';

interface ScenarioSidebarProps {
  scenarios: ScenarioItem[];
  activeId: string | null;
  profileVariant: ProfileVariant;
  prefsText: string;
  maxTravelMinutes: string;
  transportMode: TransportMode;
  fixedScheduleCount: number;
  isRunning: boolean;
  isAbRunning: boolean;
  isSavingProfile: boolean;
  hasProfileB: boolean;
  onSelectScenario: (sc: ScenarioItem) => void;
  onOpenCreateRoom: () => void;
  onOpenFixedSchedule: () => void;
  onSaveProfile: () => void;
  onProfileVariantChange: (variant: ProfileVariant) => void;
  onPrefsTextChange: (value: string) => void;
  onMaxTravelChange: (value: string) => void;
  onTransportModeChange: (mode: TransportMode) => void;
  onRunAb: () => void;
}

const sidebarScrollStyle: CSSProperties = {
  overflowY: 'auto',
  height: '100%',
  flexShrink: 0,
};

const PROFILE_OPTIONS = [
  {value: 'default', label: '기본 프로필 (Default)'},
  {value: 'profile_b', label: '프로필 B (자차 · 주차 필수)'},
];

const TRANSPORT_OPTIONS = [
  {value: 'transit', label: '대중교통 (transit)'},
  {value: 'car', label: '자차 (car)'},
  {value: 'walk', label: '도보 (walk)'},
];

export function ScenarioSidebar({
  scenarios,
  activeId,
  profileVariant,
  prefsText,
  maxTravelMinutes,
  transportMode,
  fixedScheduleCount,
  isRunning,
  isAbRunning,
  isSavingProfile,
  hasProfileB,
  onSelectScenario,
  onOpenCreateRoom,
  onOpenFixedSchedule,
  onSaveProfile,
  onProfileVariantChange,
  onPrefsTextChange,
  onMaxTravelChange,
  onTransportModeChange,
  onRunAb,
}: ScenarioSidebarProps) {
  return (
    <Section
      variant="section"
      width={300}
      padding={4}
      dividers={['end']}
      style={sidebarScrollStyle}>
      <VStack gap={4}>
        <HStack gap={2} vAlign="center" width="100%">
          <StackItem size="fill">
            <VStack gap={0}>
              <Heading level={2}>모임 채팅방</Heading>
              <Text type="supporting" color="secondary">
                SQLite 영속 · {scenarios.length}개 방
              </Text>
            </VStack>
          </StackItem>
          <Button
            label="새 모임방"
            variant="primary"
            size="sm"
            icon={<Icon icon={PlusIcon} size="sm" />}
            onClick={onOpenCreateRoom}
          />
        </HStack>

        <List density="balanced" edge="outset" hasDividers>
          {scenarios.map(sc => {
            const isSelected = sc.scenario_id === activeId;
            const isLocked = sc.room_status === 'CONFIRMED_LOCKED';
            const isCustom = sc.is_preset === false;
            const roomName = sc.room_name ?? sc.title;
            const lastMsg = sc.messages[sc.messages.length - 1];
            const preview = lastMsg
              ? `${lastMsg.sender}: ${lastMsg.text}`
              : sc.title;

            return (
              <ListItem
                key={sc.scenario_id}
                itemKey={sc.scenario_id}
                isSelected={isSelected}
                startContent={<Avatar name={roomName} size="sm" />}
                label={roomName}
                description={preview}
                endContent={
                  <Token
                    label={
                      isCustom
                        ? '비공개'
                        : isLocked
                          ? '확정'
                          : (sc.short_tag ?? 'OPEN')
                    }
                    size="sm"
                    color={isCustom ? 'purple' : isLocked ? 'gray' : 'blue'}
                  />
                }
                onClick={() => onSelectScenario(sc)}
              />
            );
          })}
        </List>

        <Divider />

        <VStack gap={3}>
          <HStack gap={2} vAlign="center" width="100%">
            <StackItem size="fill">
              <Heading level={3}>내 모임 프로필</Heading>
            </StackItem>
            <Button
              label={`고정 일정 (${fixedScheduleCount})`}
              variant="secondary"
              size="sm"
              icon={<Icon icon={CalendarDaysIcon} size="sm" />}
              isDisabled={!activeId}
              onClick={onOpenFixedSchedule}
            />
          </HStack>

          <Selector
            label="프로필 프리셋"
            width="100%"
            options={PROFILE_OPTIONS}
            value={profileVariant}
            description={
              hasProfileB
                ? 's06 A/B 비교 프리셋을 바로 전환할 수 있습니다.'
                : '기본 프로필 또는 커스텀 제약을 적용합니다.'
            }
            onChange={val => onProfileVariantChange(val as ProfileVariant)}
          />

          <TextArea
            label="선호 / 불호 제약 (줄바꿈 구분)"
            width="100%"
            rows={3}
            value={prefsText}
            placeholder="예: 싫어요: 시끄러운 이자카야"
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

          <Button
            label="프로필 저장 (영속)"
            variant="secondary"
            width="100%"
            size="sm"
            icon={<Icon icon={BookmarkIcon} size="sm" />}
            isLoading={isSavingProfile}
            isDisabled={!activeId || profileVariant !== 'default'}
            onClick={onSaveProfile}
          />
        </VStack>

        <Button
          label="s06 A/B 개인화 비교"
          variant="secondary"
          width="100%"
          icon={<Icon icon={ArrowsRightLeftIcon} size="sm" />}
          isLoading={isAbRunning}
          isDisabled={isRunning}
          onClick={onRunAb}
        />
      </VStack>
    </Section>
  );
}
