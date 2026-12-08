import {useState, type CSSProperties} from 'react';
import {VStack, HStack, StackItem} from '@astryxdesign/core/Layout';
import {Section} from '@astryxdesign/core/Section';
import {List, ListItem} from '@astryxdesign/core/List';
import {Avatar} from '@astryxdesign/core/Avatar';
import {Token} from '@astryxdesign/core/Token';
import {Card} from '@astryxdesign/core/Card';
import {Text, Heading} from '@astryxdesign/core/Text';
import {Button} from '@astryxdesign/core/Button';
import {Divider} from '@astryxdesign/core/Divider';
import {Icon} from '@astryxdesign/core/Icon';
import {
  PlusIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  AdjustmentsHorizontalIcon,
} from '@heroicons/react/24/outline';
import type {AuthUser, ScenarioItem} from '../types';

interface ScenarioSidebarProps {
  scenarios: ScenarioItem[];
  activeId: string | null;
  authUser: AuthUser | null;
  fixedScheduleCount: number;
  onSelectScenario: (sc: ScenarioItem) => void;
  onOpenCreateRoom: () => void;
  onOpenAuth: () => void;
  onOpenProfileSettings: () => void;
}

const sidebarScrollStyle: CSSProperties = {
  overflowY: 'auto',
  height: '100%',
  flexShrink: 0,
};

export function ScenarioSidebar({
  scenarios,
  activeId,
  authUser,
  fixedScheduleCount,
  onSelectScenario,
  onOpenCreateRoom,
  onOpenAuth,
  onOpenProfileSettings,
}: ScenarioSidebarProps) {
  const privateRooms = scenarios.filter(s => s.is_preset === false);
  const demoRooms = scenarios.filter(s => s.is_preset !== false);
  const [demoOverride, setDemoOverride] = useState<boolean | null>(null);
  const showDemoRooms =
    demoOverride !== null ? demoOverride : privateRooms.length === 0;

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
              <Heading level={2}>모임 톡</Heading>
              <Text type="supporting" color="secondary">
                {privateRooms.length > 0
                  ? `내 모임방 ${privateRooms.length}개`
                  : '초대 전용 비공개 채팅'}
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

        <VStack gap={2}>
          <Text type="label" weight="semibold" color="secondary">
            내 모임방
          </Text>
          {privateRooms.length > 0 ? (
            <List density="balanced" edge="outset" hasDividers>
              {privateRooms.map(sc => {
                const isSelected = sc.scenario_id === activeId;
                const isLocked = sc.room_status === 'CONFIRMED_LOCKED';
                const roomName = sc.room_name ?? sc.title;
                const lastMsg = sc.messages[sc.messages.length - 1];
                const preview = lastMsg
                  ? `${lastMsg.sender}: ${lastMsg.text}`
                  : sc.title;
                const memberCount = (sc.participants ?? []).length;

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
                        label={isLocked ? '확정' : `${memberCount}명`}
                        size="sm"
                        color={isLocked ? 'gray' : 'purple'}
                      />
                    }
                    onClick={() => onSelectScenario(sc)}
                  />
                );
              })}
            </List>
          ) : (
            <Card variant="muted" padding={3}>
              <VStack gap={2}>
                <Text type="supporting" color="secondary">
                  {authUser
                    ? '아직 만든 모임방이 없어요. 친구들과 쓸 비공개 모임방을 만들어 보세요.'
                    : '로그인하면 초대받은 친구만 들어오는 비공개 모임방을 만들 수 있어요.'}
                </Text>
                {authUser ? (
                  <Button
                    label="첫 모임방 만들기"
                    variant="primary"
                    size="sm"
                    width="100%"
                    icon={<Icon icon={PlusIcon} size="sm" />}
                    onClick={onOpenCreateRoom}
                  />
                ) : (
                  <Button
                    label="로그인하고 방 만들기"
                    variant="secondary"
                    size="sm"
                    width="100%"
                    onClick={onOpenAuth}
                  />
                )}
              </VStack>
            </Card>
          )}
        </VStack>

        <Divider />

        <VStack gap={2}>
          <Button
            label={`체험용 데모 방 (${demoRooms.length})`}
            variant="ghost"
            size="sm"
            width="100%"
            icon={
              <Icon
                icon={showDemoRooms ? ChevronDownIcon : ChevronRightIcon}
                size="sm"
              />
            }
            onClick={() => setDemoOverride(!showDemoRooms)}
          />
          {showDemoRooms && (
            <List density="balanced" edge="outset" hasDividers>
              {demoRooms.map(sc => {
                const isSelected = sc.scenario_id === activeId;
                const isLocked = sc.room_status === 'CONFIRMED_LOCKED';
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
                          isLocked ? '확정' : (sc.short_tag ?? '데모')
                        }
                        size="sm"
                        color={isLocked ? 'gray' : 'blue'}
                      />
                    }
                    onClick={() => onSelectScenario(sc)}
                  />
                );
              })}
            </List>
          )}
        </VStack>

        <Divider />

        <Button
          label={`내 취향 · 고정 일정 (${fixedScheduleCount})`}
          variant="secondary"
          size="sm"
          width="100%"
          icon={<Icon icon={AdjustmentsHorizontalIcon} size="sm" />}
          onClick={onOpenProfileSettings}
        />
      </VStack>
    </Section>
  );
}
