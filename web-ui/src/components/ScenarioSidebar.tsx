import type {CSSProperties} from 'react';
import {VStack, HStack, StackItem} from '@astryxdesign/core/Layout';
import {Section} from '@astryxdesign/core/Section';
import {ClickableCard} from '@astryxdesign/core/ClickableCard';
import {Text, Heading} from '@astryxdesign/core/Text';
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Divider} from '@astryxdesign/core/Divider';
import {Selector} from '@astryxdesign/core/Selector';
import {TextArea} from '@astryxdesign/core/TextArea';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Icon} from '@astryxdesign/core/Icon';
import {PlayIcon, ArrowsRightLeftIcon} from '@heroicons/react/24/outline';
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
  isRunning: boolean;
  isAbRunning: boolean;
  hasProfileB: boolean;
  onSelectScenario: (sc: ScenarioItem) => void;
  onProfileVariantChange: (variant: ProfileVariant) => void;
  onPrefsTextChange: (value: string) => void;
  onMaxTravelChange: (value: string) => void;
  onTransportModeChange: (mode: TransportMode) => void;
  onRun: () => void;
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
  isRunning,
  isAbRunning,
  hasProfileB,
  onSelectScenario,
  onProfileVariantChange,
  onPrefsTextChange,
  onMaxTravelChange,
  onTransportModeChange,
  onRun,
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
        <VStack gap={1}>
          <Heading level={2}>시나리오</Heading>
          <Text type="supporting" color="secondary">
            행동·침묵·재학습 6종 골든 케이스
          </Text>
        </VStack>

        <VStack gap={2}>
          {scenarios.map(sc => {
            const isSelected = sc.scenario_id === activeId;
            const isLocked = sc.room_status === 'CONFIRMED_LOCKED';
            return (
              <ClickableCard
                key={sc.scenario_id}
                label={`${sc.scenario_id}: ${sc.title}`}
                variant={isSelected ? 'blue' : 'default'}
                elevation={isSelected ? 'low' : 'none'}
                padding={2}
                onClick={() => onSelectScenario(sc)}>
                <VStack gap={1} width="100%">
                  <HStack gap={2} vAlign="center" width="100%">
                    <StackItem size="fill">
                      <Text
                        type="supporting"
                        weight="semibold"
                        color={isSelected ? 'accent' : 'secondary'}>
                        {sc.scenario_id}
                      </Text>
                    </StackItem>
                    {isLocked && (
                      <Badge label="확정 잠금" variant="neutral" />
                    )}
                  </HStack>
                  <Text type="label" maxLines={2}>
                    {sc.title}
                  </Text>
                  <Text type="supporting" color="secondary">
                    대화 {sc.messages.length}건 · 이벤트 {sc.event_count}건
                  </Text>
                </VStack>
              </ClickableCard>
            );
          })}
        </VStack>

        <Divider />

        <VStack gap={3}>
          <Heading level={3}>개인화 프로파일</Heading>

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
        </VStack>

        <VStack gap={2}>
          <Button
            label="이벤트 재생 실행"
            variant="primary"
            width="100%"
            icon={<Icon icon={PlayIcon} size="sm" />}
            isLoading={isRunning}
            isDisabled={!activeId || isAbRunning}
            onClick={onRun}
          />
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
      </VStack>
    </Section>
  );
}
