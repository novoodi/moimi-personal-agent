import {useEffect, useRef, useState, type CSSProperties} from 'react';
import {Theme} from '@astryxdesign/core/theme';
import {
  HStack,
  VStack,
  StackItem,
  Layout,
  LayoutContent,
} from '@astryxdesign/core/Layout';
import {Text, Heading} from '@astryxdesign/core/Text';
import {
  ChatComposer,
  ChatComposerInput,
  ChatLayout,
  ChatMessage,
  ChatMessageBubble,
  ChatMessageList,
  ChatMessageMetadata,
  ChatSystemMessage,
  ChatToolCalls,
} from '@astryxdesign/core/Chat';
import {Avatar} from '@astryxdesign/core/Avatar';
import {ClickableCard} from '@astryxdesign/core/ClickableCard';
import {Section} from '@astryxdesign/core/Section';
import {Timestamp} from '@astryxdesign/core/Timestamp';
import {Button} from '@astryxdesign/core/Button';
import {Badge, type BadgeProps} from '@astryxdesign/core/Badge';
import {Icon} from '@astryxdesign/core/Icon';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {Toolbar} from '@astryxdesign/core/Toolbar';
import {useResizable, ResizeHandle} from '@astryxdesign/core/Resizable';
import {rtlStyles} from '@astryxdesign/core/utils';
import {useToast} from '@astryxdesign/core/Toast';
import {VisuallyHidden} from '@astryxdesign/core/VisuallyHidden';
import {
  Bars3Icon,
  SunIcon,
  MoonIcon,
  PlayIcon,
  ArrowsRightLeftIcon,
  ShieldCheckIcon,
  ChevronRightIcon,
} from '@heroicons/react/24/outline';
import {themes, defaultThemeSlug} from './astryx-themes';
import {fetchScenarios, runAbTest, runScenario, submitHitl} from './api';
import type {
  AbTestResult,
  FinalStatus,
  HitlDecision,
  ProfileVariant,
  ScenarioItem,
  ScenarioRunResult,
  TransportMode,
} from './types';
import {ScenarioSidebar} from './components/ScenarioSidebar';
import {InspectorPanel, type InspectorTab} from './components/InspectorPanel';

const MOBILE_MAX_WIDTH = 767;

const rootStyle: CSSProperties = {
  height: '100dvh',
  minHeight: '100dvh',
  width: '100%',
  minWidth: '100%',
  containerType: 'inline-size',
  containerName: 'artifact',
};

const chatColumnStyle: CSSProperties = {
  flex: 1,
  width: '100%',
  minWidth: 0,
  height: '100%',
};

const chatLayoutStyle: CSSProperties = {
  flex: 1,
  minHeight: 0,
};

const artifactPanelWidthVar = (size: number | string): CSSProperties =>
  ({
    '--artifact-panel-width': typeof size === 'number' ? `${size}px` : size,
  }) as CSSProperties;

const AI_CHAT_CSS = `
html, body, #root {
  width: 100%;
  height: 100%;
  margin: 0;
}
.ai-chat-resize-handle {
  display: flex;
}
.ai-chat-column-beside-handle {
  padding-inline-end: var(--spacing-2);
}
.ai-chat-artifact-panel {
  overflow: hidden;
  display: flex;
  flex-direction: column;
  width: var(--artifact-panel-width);
  flex-shrink: 0;
}
@container artifact (max-width: ${MOBILE_MAX_WIDTH}px) {
  .ai-chat-resize-handle {
    display: none;
  }
  .ai-chat-column-beside-handle {
    padding-inline-end: 0;
  }
  .ai-chat-artifact-panel {
    display: none;
    width: 100%;
    flex-shrink: 1;
  }
}
`;

interface LiveMessage {
  id: string;
  sender: string;
  timestamp: string;
  text: string;
}

function statusBadgeVariant(status: FinalStatus): BadgeProps['variant'] {
  if (status === 'APPROVED' || status === 'DIGEST_READY') return 'success';
  if (status === 'PENDING_APPROVAL' || status === 'EDITED') return 'warning';
  if (status === 'REJECTED' || status === 'FAILED') return 'error';
  return 'neutral';
}

function MoimiConsole({
  colorMode,
  onToggleColorMode,
}: {
  colorMode: 'light' | 'dark';
  onToggleColorMode: () => void;
}) {
  const showToast = useToast();
  const [scenarios, setScenarios] = useState<ScenarioItem[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [profileVariant, setProfileVariant] =
    useState<ProfileVariant>('default');
  const [prefsText, setPrefsText] = useState('');
  const [maxTravelMinutes, setMaxTravelMinutes] = useState('30');
  const [transportMode, setTransportMode] = useState<TransportMode>('transit');

  const [runResult, setRunResult] = useState<ScenarioRunResult | null>(null);
  const [abResult, setAbResult] = useState<AbTestResult | null>(null);
  const [liveMessages, setLiveMessages] = useState<LiveMessage[]>([]);
  const [liveInput, setLiveInput] = useState('');

  const [isLoadingScenarios, setIsLoadingScenarios] = useState(true);
  const [isRunning, setIsRunning] = useState(false);
  const [isHitlSubmitting, setIsHitlSubmitting] = useState(false);
  const [isAbRunning, setIsAbRunning] = useState(false);

  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [isArtifactOpen, setIsArtifactOpen] = useState(true);
  const [isArtifactDialogOpen, setIsArtifactDialogOpen] = useState(false);
  const [inspectorTab, setInspectorTab] =
    useState<InspectorTab>('deliverables');

  const rootRef = useRef<HTMLElement>(null);
  const artifactResize = useResizable({
    defaultSize: 480,
    minSize: 380,
    maxSize: 820,
    autoSaveId: 'moimi-proactive-inspector',
  });

  const activeScenario =
    scenarios.find(s => s.scenario_id === activeId) ?? null;

  const applyScenarioSelection = (sc: ScenarioItem) => {
    setActiveId(sc.scenario_id);
    setProfileVariant('default');
    setPrefsText((sc.user_profile.preferences || []).join('\n'));
    setMaxTravelMinutes(String(sc.user_profile.max_travel_minutes || 30));
    setTransportMode(sc.user_profile.transport_mode || 'transit');
    setRunResult(null);
    setLiveMessages([]);
    setInspectorTab('deliverables');
  };

  useEffect(() => {
    let active = true;
    fetchScenarios()
      .then(list => {
        if (!active) return;
        setScenarios(list);
        if (list.length > 0) {
          applyScenarioSelection(list[0]);
        }
      })
      .catch(err => {
        if (!active) return;
        showToast({
          type: 'error',
          body: `시나리오 로드 실패: ${err instanceof Error ? err.message : String(err)}`,
          uniqueID: 'load-error',
        });
      })
      .finally(() => {
        if (active) setIsLoadingScenarios(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleProfileVariantChange = (next: ProfileVariant) => {
    setProfileVariant(next);
    if (!activeScenario) return;
    const profile =
      next === 'profile_b' && activeScenario.profile_b
        ? activeScenario.profile_b
        : activeScenario.user_profile;
    setPrefsText((profile.preferences || []).join('\n'));
    setMaxTravelMinutes(String(profile.max_travel_minutes || 30));
    setTransportMode(profile.transport_mode || 'transit');
  };

  const openInspector = (tab?: InspectorTab) => {
    if (tab) setInspectorTab(tab);
    const width = rootRef.current?.offsetWidth ?? Infinity;
    if (width <= MOBILE_MAX_WIDTH) {
      setIsArtifactDialogOpen(true);
    } else {
      setIsArtifactOpen(true);
    }
  };

  const executeRun = async (customEventText?: string) => {
    if (!activeId) return;
    setIsRunning(true);
    try {
      const prefs = prefsText
        .split('\n')
        .map(s => s.trim())
        .filter(Boolean);
      const parsedMinutes = parseInt(maxTravelMinutes || '30', 10);
      const result = await runScenario({
        scenario_id: activeId,
        profile_variant: profileVariant,
        custom_preferences: profileVariant === 'default' ? prefs : null,
        custom_max_travel_minutes: Number.isNaN(parsedMinutes)
          ? 30
          : parsedMinutes,
        custom_transport_mode: transportMode,
        custom_event_text: customEventText,
      });
      setRunResult(result);
      openInspector(result.final_status === 'SILENT' ? 'gates' : 'deliverables');
    } catch (err) {
      showToast({
        type: 'error',
        body: `실행 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'run-error',
      });
    } finally {
      setIsRunning(false);
    }
  };

  const handleLiveSubmit = (value: string) => {
    const trimmed = value.trim();
    if (!trimmed || !activeScenario) return;
    setLiveInput('');
    setLiveMessages(prev => [
      ...prev,
      {
        id: `live-${Date.now()}`,
        sender: activeScenario.user_profile.name,
        timestamp: new Date().toISOString(),
        text: trimmed,
      },
    ]);
    void executeRun(trimmed);
  };

  const handleHitlDecision = async (decision: HitlDecision, note: string) => {
    if (!runResult) return;
    setIsHitlSubmitting(true);
    try {
      const updated = await submitHitl({
        run_id: runResult.run_id,
        decision,
        note: note.trim(),
        edited_start: decision === 'edit' ? '19:30' : null,
      });
      setRunResult(updated);
      if (updated.updated_preferences && updated.updated_preferences.length > 0) {
        setPrefsText(updated.updated_preferences.join('\n'));
      }
      showToast({
        body:
          decision === 'approve'
            ? '외부 캘린더 및 단톡방 공지가 승인 반영되었습니다.'
            : decision === 'edit'
              ? '19:30으로 수정 승인 반영되었습니다.'
              : '거절되었으며 선호 제약이 재학습되었습니다.',
        uniqueID: 'hitl-done',
      });
    } catch (err) {
      showToast({
        type: 'error',
        body: `HITL 처리 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'hitl-error',
      });
    } finally {
      setIsHitlSubmitting(false);
    }
  };

  const handleRunAb = async () => {
    setIsAbRunning(true);
    try {
      const result = await runAbTest();
      setAbResult(result);
      openInspector('ab');
      showToast({
        body: 's06 프로필 A / B 개인화 비교 실행이 완료되었습니다.',
        uniqueID: 'ab-done',
      });
    } catch (err) {
      showToast({
        type: 'error',
        body: `A/B 비교 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'ab-error',
      });
    } finally {
      setIsAbRunning(false);
    }
  };

  const pkg = runResult?.prepared_package;
  const lastGate = runResult?.gates[runResult.gates.length - 1];

  return (
    <VStack ref={rootRef} style={rootStyle}>
      <style>{AI_CHAT_CSS}</style>
      <Layout
        height="fill"
        header={
          <Section variant="section" padding={0} dividers={['bottom']}>
            <Toolbar
              label="모이미 퍼스널 에이전트 상단 도구 모음"
              size="sm"
              startContent={
                <HStack gap={2} vAlign="center">
                  <Button
                    label="시나리오 패널 토글"
                    variant="ghost"
                    isIconOnly
                    icon={<Icon icon={Bars3Icon} size="sm" />}
                    onClick={() => setIsSidebarOpen(prev => !prev)}
                  />
                  <VStack gap={0}>
                    <Heading level={2} accessibilityLevel={1}>
                      모이미 퍼스널 에이전트
                    </Heading>
                    <Text type="supporting" color="secondary">
                      LangChain Deep Agents × 6단 판단 관문
                    </Text>
                  </VStack>
                </HStack>
              }
              endContent={
                <HStack gap={2} vAlign="center">
                  <Button
                    label={
                      colorMode === 'light'
                        ? '다크 모드로 전환'
                        : '라이트 모드로 전환'
                    }
                    variant="ghost"
                    isIconOnly
                    icon={
                      <Icon
                        icon={colorMode === 'light' ? MoonIcon : SunIcon}
                        size="sm"
                      />
                    }
                    onClick={onToggleColorMode}
                  />
                  <Button
                    label="A/B 비교"
                    variant="secondary"
                    icon={<Icon icon={ArrowsRightLeftIcon} size="sm" />}
                    isLoading={isAbRunning}
                    isDisabled={isRunning}
                    onClick={() => void handleRunAb()}
                  />
                  <Button
                    label="이벤트 재생"
                    variant="primary"
                    icon={<Icon icon={PlayIcon} size="sm" />}
                    isLoading={isRunning}
                    isDisabled={!activeId || isAbRunning}
                    onClick={() => void executeRun()}
                  />
                  {!isArtifactOpen && (
                    <Button
                      label="인스펙터 열기"
                      variant="ghost"
                      isIconOnly
                      icon={<Icon icon={ShieldCheckIcon} size="sm" />}
                      onClick={() => openInspector()}
                    />
                  )}
                </HStack>
              }
            />
          </Section>
        }
        content={
          <LayoutContent role="main" padding={0}>
            <VisuallyHidden as="h1">모이미 퍼스널 에이전트 콘솔</VisuallyHidden>
            <HStack height="100%">
              {isSidebarOpen && (
                <ScenarioSidebar
                  scenarios={scenarios}
                  activeId={activeId}
                  profileVariant={profileVariant}
                  prefsText={prefsText}
                  maxTravelMinutes={maxTravelMinutes}
                  transportMode={transportMode}
                  isRunning={isRunning}
                  isAbRunning={isAbRunning}
                  hasProfileB={Boolean(activeScenario?.has_profile_b)}
                  onSelectScenario={applyScenarioSelection}
                  onProfileVariantChange={handleProfileVariantChange}
                  onPrefsTextChange={setPrefsText}
                  onMaxTravelChange={setMaxTravelMinutes}
                  onTransportModeChange={setTransportMode}
                  onRun={() => void executeRun()}
                  onRunAb={() => void handleRunAb()}
                />
              )}

              <VStack
                style={chatColumnStyle}
                className={
                  isArtifactOpen ? 'ai-chat-column-beside-handle' : undefined
                }>
                <ChatLayout
                  density="balanced"
                  style={chatLayoutStyle}
                  composer={
                    <ChatComposer
                      value={liveInput}
                      onChange={setLiveInput}
                      onSubmit={handleLiveSubmit}
                      isDisabled={!activeId || isRunning}
                      placeholder={
                        activeScenario
                          ? `${activeScenario.user_profile.name}님 단톡방에 실시간 이벤트 메시지 보내기...`
                          : '시나리오를 불러오는 중...'
                      }
                      input={<ChatComposerInput />}
                      footerActions={
                        activeScenario ? (
                          <Text type="supporting" color="secondary">
                            {activeScenario.room_id} ·{' '}
                            {activeScenario.room_status} · 목표:{' '}
                            {activeScenario.user_profile.goal}
                          </Text>
                        ) : null
                      }
                    />
                  }>
                  <ChatMessageList>
                    {isLoadingScenarios && (
                      <ChatSystemMessage>
                        시나리오 목록을 불러오는 중입니다...
                      </ChatSystemMessage>
                    )}

                    {activeScenario && (
                      <>
                        <ChatSystemMessage variant="divider">
                          {activeScenario.scenario_id} · {activeScenario.room_id}
                        </ChatSystemMessage>

                        {activeScenario.messages.map(msg => {
                          const isOwner =
                            msg.sender === activeScenario.user_profile.name;
                          return (
                            <ChatMessage
                              key={msg.id}
                              sender={isOwner ? 'user' : 'assistant'}
                              avatar={
                                isOwner ? null : (
                                  <Avatar name={msg.sender} size="sm" />
                                )
                              }>
                              <ChatMessageBubble
                                name={
                                  isOwner ? null : (
                                    <Text
                                      type="supporting"
                                      weight="semibold"
                                      color="secondary">
                                      {msg.sender}
                                    </Text>
                                  )
                                }
                                metadata={
                                  <ChatMessageMetadata
                                    timestamp={
                                      <Timestamp
                                        value={msg.timestamp}
                                        format="time"
                                      />
                                    }
                                  />
                                }>
                                {msg.text}
                              </ChatMessageBubble>
                            </ChatMessage>
                          );
                        })}

                        {activeScenario.events.map(ev => {
                          if (
                            ev.source !== 'chat' ||
                            !ev.sender ||
                            ev.sender === 'system'
                          ) {
                            return (
                              <ChatSystemMessage key={ev.event_id}>
                                [{ev.source.toUpperCase()}] {ev.text}
                              </ChatSystemMessage>
                            );
                          }
                          const isOwner =
                            ev.sender === activeScenario.user_profile.name;
                          return (
                            <ChatMessage
                              key={ev.event_id}
                              sender={isOwner ? 'user' : 'assistant'}
                              avatar={
                                isOwner ? null : (
                                  <Avatar name={ev.sender} size="sm" />
                                )
                              }>
                              <ChatMessageBubble
                                name={
                                  isOwner ? null : (
                                    <Text
                                      type="supporting"
                                      weight="semibold"
                                      color="secondary">
                                      {ev.sender}
                                    </Text>
                                  )
                                }
                                metadata={
                                  <ChatMessageMetadata
                                    timestamp={
                                      <Timestamp
                                        value={ev.timestamp}
                                        format="time"
                                      />
                                    }
                                  />
                                }>
                                {ev.text}
                              </ChatMessageBubble>
                            </ChatMessage>
                          );
                        })}

                        {liveMessages.map(msg => (
                          <ChatMessage key={msg.id} sender="user">
                            <ChatMessageBubble
                              metadata={
                                <ChatMessageMetadata
                                  timestamp={
                                    <Timestamp
                                      value={msg.timestamp}
                                      format="time"
                                    />
                                  }
                                  status="delivered"
                                />
                              }>
                              {msg.text}
                            </ChatMessageBubble>
                          </ChatMessage>
                        ))}
                      </>
                    )}

                    {isRunning && (
                      <ChatSystemMessage>
                        6단 판단 관문 및 Deep Agent 실행 중...
                      </ChatSystemMessage>
                    )}

                    {runResult && runResult.final_status === 'SILENT' && (
                      <ChatSystemMessage>
                        침묵 유지 (LLM {runResult.llm_call_count}회) — Gate{' '}
                        {lastGate?.gate_number ?? 1}{' '}
                        {lastGate?.gate_name ?? 'PreFilter'}:{' '}
                        {lastGate?.reason ?? '사전 차단됨'}
                      </ChatSystemMessage>
                    )}

                    {runResult && runResult.final_status !== 'SILENT' && (
                      <ChatMessage
                        sender="assistant"
                        avatar={<Avatar name="모이미" size="md" />}>
                        {runResult.tool_calls.length > 0 && (
                          <ChatToolCalls
                            defaultIsExpanded
                            calls={runResult.tool_calls.map((tc, idx) => ({
                              key: `${tc.tool_name}-${idx}`,
                              name: tc.tool_name,
                              target: tc.result_summary,
                              status: 'complete',
                              node: tc.read_only ? 'read-only' : 'hitl-gated',
                            }))}
                          />
                        )}

                        <ChatMessageBubble
                          variant="filled"
                          name={
                            <Text
                              type="supporting"
                              weight="semibold"
                              color="secondary">
                              모이미 퍼스널 에이전트 ({runResult.llm_mode_used})
                            </Text>
                          }>
                          <VStack gap={1}>
                            <Text type="body" weight="semibold">
                              {pkg?.headline ||
                                '선제 대응 패키지 준비가 완료되었습니다.'}
                            </Text>
                            {pkg?.schedule_diff && (
                              <Text type="supporting" color="secondary">
                                일정 조정: {pkg.schedule_diff.before_summary} →{' '}
                                {pkg.schedule_diff.after_summary}
                              </Text>
                            )}
                            {pkg?.recommended_places &&
                              pkg.recommended_places.length > 0 && (
                                <Text type="supporting" color="secondary">
                                  검증 대안 장소{' '}
                                  {pkg.recommended_places.length}곳 준비됨
                                </Text>
                              )}
                          </VStack>
                        </ChatMessageBubble>

                        <ChatMessageBubble
                          variant="ghost"
                          width="100%"
                          metadata={
                            <ChatMessageMetadata
                              footer={
                                <Text
                                  type="supporting"
                                  color="secondary"
                                  hasTabularNumbers>
                                  LLM {runResult.llm_call_count}회 · 검증{' '}
                                  {runResult.verification_attempts}회
                                </Text>
                              }
                            />
                          }>
                          <ClickableCard
                            label="인스펙터에서 결과물 및 HITL 승인 제어 열기"
                            onClick={() => openInspector('deliverables')}
                            variant="muted"
                            padding={3}
                            maxWidth={440}>
                            <HStack gap={3} vAlign="center" width="100%">
                              <StackItem>
                                <Badge
                                  label={runResult.final_status}
                                  variant={statusBadgeVariant(
                                    runResult.final_status,
                                  )}
                                />
                              </StackItem>
                              <StackItem size="fill">
                                <VStack gap={0}>
                                  <Text type="label" weight="semibold">
                                    인스펙터에서 HITL 검토 · 공지 초안 확인
                                  </Text>
                                  <Text type="supporting" color="secondary">
                                    6단 관문 추적 및 승인/수정/거절
                                  </Text>
                                </VStack>
                              </StackItem>
                              <Icon
                                icon={ChevronRightIcon}
                                size="sm"
                                color="secondary"
                                xstyle={rtlStyles.mirror}
                              />
                            </HStack>
                          </ClickableCard>
                        </ChatMessageBubble>
                      </ChatMessage>
                    )}
                  </ChatMessageList>
                </ChatLayout>
              </VStack>

              {isArtifactOpen && (
                <>
                  <ResizeHandle
                    direction="horizontal"
                    resizable={artifactResize.props}
                    isReversed
                    pillPlacement="start"
                    hasDivider
                    label="프로액티브 인스펙터 너비 조절"
                    className="ai-chat-resize-handle"
                  />
                  <InspectorPanel
                    activeTab={inspectorTab}
                    onTabChange={setInspectorTab}
                    activeScenario={activeScenario}
                    runResult={runResult}
                    abResult={abResult}
                    isHitlSubmitting={isHitlSubmitting}
                    isAbRunning={isAbRunning}
                    onHitlDecision={handleHitlDecision}
                    onRunAb={handleRunAb}
                    onClose={() => setIsArtifactOpen(false)}
                    className="ai-chat-artifact-panel"
                    style={artifactPanelWidthVar(artifactResize.size)}
                  />
                </>
              )}
            </HStack>
          </LayoutContent>
        }
      />

      <Dialog
        isOpen={isArtifactDialogOpen}
        onOpenChange={setIsArtifactDialogOpen}
        purpose="info"
        variant="fullscreen">
        <Layout
          header={
            <DialogHeader
              title="프로액티브 인스펙터"
              subtitle={activeScenario?.scenario_id ?? '결과물 · HITL'}
              hasDivider
              onOpenChange={setIsArtifactDialogOpen}
            />
          }
          content={
            <LayoutContent padding={0}>
              <InspectorPanel
                activeTab={inspectorTab}
                onTabChange={setInspectorTab}
                activeScenario={activeScenario}
                runResult={runResult}
                abResult={abResult}
                isHitlSubmitting={isHitlSubmitting}
                isAbRunning={isAbRunning}
                onHitlDecision={handleHitlDecision}
                onRunAb={handleRunAb}
              />
            </LayoutContent>
          }
        />
      </Dialog>
    </VStack>
  );
}

export default function App() {
  const [colorMode, setColorMode] = useState<'light' | 'dark'>('light');
  return (
    <Theme theme={themes[defaultThemeSlug]} mode={colorMode}>
      <MoimiConsole
        colorMode={colorMode}
        onToggleColorMode={() =>
          setColorMode(prev => (prev === 'light' ? 'dark' : 'light'))
        }
      />
    </Theme>
  );
}
