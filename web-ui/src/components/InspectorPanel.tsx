import {useState, type CSSProperties} from 'react';
import {VStack, HStack, StackItem} from '@astryxdesign/core/Layout';
import {Section} from '@astryxdesign/core/Section';
import {Card} from '@astryxdesign/core/Card';
import {Text, Heading} from '@astryxdesign/core/Text';
import {Badge, type BadgeProps} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Divider} from '@astryxdesign/core/Divider';
import {TabList, Tab} from '@astryxdesign/core/TabList';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Toolbar} from '@astryxdesign/core/Toolbar';
import {Icon} from '@astryxdesign/core/Icon';
import {useToast} from '@astryxdesign/core/Toast';
import {useClipboard} from '@astryxdesign/core/hooks';
import {
  ShieldCheckIcon,
  XMarkIcon,
  ClipboardDocumentIcon,
  CheckIcon,
  PencilSquareIcon,
  NoSymbolIcon,
  ArrowsRightLeftIcon,
} from '@heroicons/react/24/outline';
import type {
  AbTestResult,
  FinalStatus,
  GateStatus,
  HitlDecision,
  PlaceCandidate,
  ScenarioItem,
  ScenarioRunResult,
} from '../types';

export type InspectorTab = 'deliverables' | 'gates' | 'ab';

interface InspectorPanelProps {
  activeTab: InspectorTab;
  onTabChange: (tab: InspectorTab) => void;
  activeScenario: ScenarioItem | null;
  runResult: ScenarioRunResult | null;
  abResult: AbTestResult | null;
  isHitlSubmitting: boolean;
  isAbRunning: boolean;
  onHitlDecision: (decision: HitlDecision, note: string) => void;
  onRunAb: () => void;
  onClose?: () => void;
  className?: string;
  style?: CSSProperties;
}

const panelScrollStyle: CSSProperties = {
  flex: 1,
  overflowY: 'auto',
};

function finalStatusVariant(status: FinalStatus): BadgeProps['variant'] {
  switch (status) {
    case 'APPROVED':
    case 'DIGEST_READY':
      return 'success';
    case 'PENDING_APPROVAL':
    case 'EDITED':
      return 'warning';
    case 'REJECTED':
    case 'FAILED':
      return 'error';
    case 'SILENT':
    default:
      return 'neutral';
  }
}

function gateStatusVariant(status: GateStatus): BadgeProps['variant'] {
  switch (status) {
    case 'PASS':
    case 'APPROVED':
      return 'green';
    case 'PENDING_APPROVAL':
    case 'RETRY':
    case 'ESCALATE':
    case 'EDITED':
      return 'orange';
    case 'REJECTED':
      return 'red';
    case 'SILENT':
    default:
      return 'neutral';
  }
}

function placeStatusVariant(
  status: PlaceCandidate['status'],
): BadgeProps['variant'] {
  if (status === 'OPEN') return 'green';
  if (status === 'CLOSED') return 'red';
  return 'orange';
}

function PlaceList({places}: {places: PlaceCandidate[]}) {
  return (
    <VStack gap={2}>
      <Heading level={4}>검증된 대안 장소</Heading>
      {places.map(place => (
        <Card key={place.name} padding={3} variant="default">
          <VStack gap={1}>
            <HStack gap={2} vAlign="center" width="100%">
              <StackItem size="fill">
                <Text type="label" weight="semibold">
                  {place.name}
                </Text>
              </StackItem>
              <Badge
                label={place.status}
                variant={placeStatusVariant(place.status)}
              />
            </HStack>
            <Text type="supporting" color="secondary" hasTabularNumbers>
              이동 {place.travel_minutes}분 · 주차{' '}
              {place.parking_available ? '가능' : '불가'}
              {place.atmosphere ? ` · ${place.atmosphere}` : ''}
            </Text>
            <Text type="supporting" color="primary">
              {place.reason}
            </Text>
          </VStack>
        </Card>
      ))}
    </VStack>
  );
}

function AbSummaryCard({
  label,
  result,
  variant,
}: {
  label: string;
  result: ScenarioRunResult;
  variant: 'muted' | 'blue';
}) {
  const pkg = result.prepared_package;
  return (
    <Card variant={variant} padding={3}>
      <VStack gap={2}>
        <HStack gap={2} vAlign="center" width="100%">
          <StackItem size="fill">
            <Text type="label" weight="semibold">
              {label}
            </Text>
          </StackItem>
          <Badge
            label={result.final_status}
            variant={finalStatusVariant(result.final_status)}
          />
        </HStack>
        <Text type="supporting" color="secondary" hasTabularNumbers>
          LLM {result.llm_call_count}회 ({result.llm_mode_used})
        </Text>
        {pkg && pkg.should_speak ? (
          <VStack gap={2}>
            <Text type="body" weight="medium">
              {pkg.headline}
            </Text>
            {pkg.recommended_places.map(p => (
              <Card key={p.name} variant="default" padding={2}>
                <VStack gap={1}>
                  <HStack gap={2} vAlign="center">
                    <StackItem size="fill">
                      <Text type="label" weight="semibold">
                        {p.name}
                      </Text>
                    </StackItem>
                    <Badge
                      label={p.status}
                      variant={placeStatusVariant(p.status)}
                    />
                  </HStack>
                  <Text type="supporting" color="secondary" hasTabularNumbers>
                    이동 {p.travel_minutes}분 · 주차{' '}
                    {p.parking_available ? '가능' : '불가'}
                  </Text>
                  <Text type="supporting">{p.reason}</Text>
                </VStack>
              </Card>
            ))}
          </VStack>
        ) : (
          <Text type="supporting" color="secondary">
            개입 패키지 없음 ({pkg?.silence_reason || '침묵'})
          </Text>
        )}
      </VStack>
    </Card>
  );
}

export function InspectorPanel({
  activeTab,
  onTabChange,
  activeScenario,
  runResult,
  abResult,
  isHitlSubmitting,
  isAbRunning,
  onHitlDecision,
  onRunAb,
  onClose,
  className,
  style,
}: InspectorPanelProps) {
  const [hitlNote, setHitlNote] = useState('');
  const showToast = useToast();
  const {copy} = useClipboard({announce: '공지 초안이 복사되었습니다'});

  const pkg = runResult?.prepared_package;

  const handleCopyNotice = () => {
    if (!pkg?.notice_draft) return;
    void copy(pkg.notice_draft).then(ok => {
      showToast({
        body: ok ? '단톡방 공지 초안을 복사했습니다.' : '복사에 실패했습니다.',
        uniqueID: 'copy-notice',
      });
    });
  };

  return (
    <Card
      variant="transparent"
      height="100%"
      padding={0}
      className={className}
      style={style}>
      <Toolbar
        label="프로액티브 인스펙터"
        dividers={['bottom']}
        startContent={
          <HStack gap={2} vAlign="center">
            <Icon icon={ShieldCheckIcon} size="sm" color="secondary" />
            <VStack gap={0}>
              <Text type="label" weight="semibold">
                에이전트 검증 패널
              </Text>
              <Text type="supporting" color="secondary" maxLines={1}>
                6단 관문 · HITL · A/B 비교 (
                {activeScenario?.short_tag ?? '대기'})
              </Text>
            </VStack>
          </HStack>
        }
        endContent={
          onClose != null ? (
            <Button
              label="인스펙터 닫기"
              variant="ghost"
              size="sm"
              isIconOnly
              icon={<Icon icon={XMarkIcon} size="sm" />}
              onClick={onClose}
            />
          ) : null
        }
      />

      <Section variant="transparent" padding={0} dividers={['bottom']}>
        <TabList
          value={activeTab}
          onChange={v => onTabChange(v as InspectorTab)}
          size="sm"
          layout="fill"
          role="tablist">
          <Tab
            value="deliverables"
            label="결과물 · HITL"
            panelId="panel-deliverables"
          />
          <Tab value="gates" label="6단 관문" panelId="panel-gates" />
          <Tab value="ab" label="A/B 비교" panelId="panel-ab" />
        </TabList>
      </Section>

      <Section variant="transparent" padding={4} style={panelScrollStyle}>
        {activeTab === 'deliverables' && (
          <VStack gap={4} id="panel-deliverables">
            {runResult == null ? (
              <VStack gap={3}>
                <Card variant="muted" padding={3}>
                  <VStack gap={1}>
                    <Heading level={3}>실행 대기 중</Heading>
                    <Text type="supporting" color="secondary">
                      좌측에서 시나리오를 선택해 &quot;이벤트 재생 실행&quot;을
                      누르거나, 하단 입력창에 실시간 단톡방 메시지를
                      입력하세요.
                    </Text>
                  </VStack>
                </Card>

                {activeScenario && activeScenario.calendar_events.length > 0 && (
                  <VStack gap={2}>
                    <Heading level={4}>등록된 캘린더 일정</Heading>
                    {activeScenario.calendar_events.map(ev => (
                      <Card key={ev.event_id} padding={3}>
                        <VStack gap={1}>
                          <HStack gap={2} vAlign="center">
                            <StackItem size="fill">
                              <Text type="label" weight="semibold">
                                {ev.title}
                              </Text>
                            </StackItem>
                            <Badge label={ev.status} variant="neutral" />
                          </HStack>
                          <Text type="supporting" color="secondary">
                            {ev.date} {ev.start_time}~{ev.end_time} ·{' '}
                            {ev.location}
                          </Text>
                        </VStack>
                      </Card>
                    ))}
                  </VStack>
                )}
              </VStack>
            ) : (
              <VStack gap={4}>
                <Card variant="muted" padding={3}>
                  <VStack gap={1}>
                    <HStack gap={2} vAlign="center" wrap="wrap">
                      <Badge
                        label={runResult.final_status}
                        variant={finalStatusVariant(runResult.final_status)}
                      />
                      <Text
                        type="supporting"
                        color="secondary"
                        hasTabularNumbers>
                        LLM {runResult.llm_call_count}회 (
                        {runResult.llm_mode_used})
                      </Text>
                      <Text type="supporting" color="secondary">
                        · 외부 상태:{' '}
                        {runResult.external_state_mutated
                          ? '반영 완료'
                          : '미변경(안전)'}
                      </Text>
                    </HStack>
                    {runResult.langsmith_run_url && (
                      <Text type="supporting" color="secondary">
                        LangSmith: {runResult.langsmith_run_url}
                      </Text>
                    )}
                  </VStack>
                </Card>

                {!pkg || !pkg.should_speak ? (
                  <Card variant="default" padding={3}>
                    <VStack gap={1}>
                      <Heading level={3}>침묵 유지 (개입 안 함)</Heading>
                      <Text type="supporting" color="secondary">
                        {pkg?.silence_reason ||
                          runResult.gates[runResult.gates.length - 1]?.reason ||
                          '사전 관문에서 차단되어 불필요한 알림과 LLM 호출을 막았습니다.'}
                      </Text>
                    </VStack>
                  </Card>
                ) : (
                  <VStack gap={3}>
                    <Heading level={3}>{pkg.headline}</Heading>

                    {pkg.schedule_diff && (
                      <Card variant="muted" padding={3}>
                        <VStack gap={1}>
                          <Text type="label" weight="semibold">
                            일정 변경 제안 (Diff)
                          </Text>
                          <Text type="supporting" color="secondary">
                            Before: {pkg.schedule_diff.before_summary}
                          </Text>
                          <Text type="supporting" color="primary" weight="medium">
                            After: {pkg.schedule_diff.after_summary}
                          </Text>
                        </VStack>
                      </Card>
                    )}

                    {pkg.recommended_places.length > 0 && (
                      <PlaceList places={pkg.recommended_places} />
                    )}

                    <Card variant="default" padding={3}>
                      <VStack gap={2}>
                        <HStack gap={2} vAlign="center" width="100%">
                          <StackItem size="fill">
                            <Text type="label" weight="semibold">
                              단톡방 공지 초안
                            </Text>
                          </StackItem>
                          <Button
                            label="복사"
                            size="sm"
                            variant="ghost"
                            icon={
                              <Icon icon={ClipboardDocumentIcon} size="sm" />
                            }
                            onClick={handleCopyNotice}
                          />
                        </HStack>
                        <VStack gap={1}>
                          {pkg.notice_draft.split('\n').map((line, i) => (
                            <Text key={i} as="p" type="body">
                              {line || ' '}
                            </Text>
                          ))}
                        </VStack>
                      </VStack>
                    </Card>

                    {pkg.citations.length > 0 && (
                      <VStack gap={1}>
                        <Heading level={4}>원문 근거 (Citations)</Heading>
                        {pkg.citations.map((c, idx) => (
                          <Text
                            key={`${c.source_id}-${idx}`}
                            type="supporting"
                            color="secondary">
                            [{c.source_id}] {c.quote}
                          </Text>
                        ))}
                      </VStack>
                    )}
                  </VStack>
                )}

                {runResult.final_status === 'PENDING_APPROVAL' && (
                  <>
                    <Divider />
                    <Card variant="blue" padding={3}>
                      <VStack gap={3}>
                        <VStack gap={1}>
                          <Heading level={3}>
                            외부 반영 승인 대기 (HITL)
                          </Heading>
                          <Text type="supporting" color="secondary">
                            사용자가 승인하기 전까지 실제 캘린더와 단톡방 공지는
                            변경되지 않습니다.
                          </Text>
                        </VStack>
                        <TextInput
                          label="수정 시작시각 또는 거절 사유"
                          width="100%"
                          value={hitlNote}
                          placeholder="예: 시끄러운 이자카야는 싫어요"
                          onChange={setHitlNote}
                        />
                        <HStack gap={2} wrap="wrap">
                          <Button
                            label="승인 반영"
                            variant="primary"
                            size="sm"
                            icon={<Icon icon={CheckIcon} size="sm" />}
                            isLoading={isHitlSubmitting}
                            onClick={() => onHitlDecision('approve', hitlNote)}
                          />
                          <Button
                            label="19:30 수정"
                            variant="secondary"
                            size="sm"
                            icon={<Icon icon={PencilSquareIcon} size="sm" />}
                            isLoading={isHitlSubmitting}
                            onClick={() => onHitlDecision('edit', hitlNote)}
                          />
                          <Button
                            label="거절 + 선호 학습"
                            variant="destructive"
                            size="sm"
                            icon={<Icon icon={NoSymbolIcon} size="sm" />}
                            isLoading={isHitlSubmitting}
                            onClick={() => onHitlDecision('reject', hitlNote)}
                          />
                        </HStack>
                      </VStack>
                    </Card>
                  </>
                )}
              </VStack>
            )}
          </VStack>
        )}

        {activeTab === 'gates' && (
          <VStack gap={2} id="panel-gates">
            {runResult == null ? (
              <Text type="supporting" color="secondary">
                시나리오를 실행하면 Gate 1~6 판단 로그가 순서대로 표시됩니다.
              </Text>
            ) : (
              runResult.gates.map((gate, idx) => (
                <Card
                  key={`${gate.gate_number}-${gate.status}-${idx}`}
                  variant="default"
                  padding={3}>
                  <VStack gap={1}>
                    <HStack gap={2} vAlign="center" wrap="wrap" width="100%">
                      <StackItem size="fill">
                        <Text type="label" weight="semibold">
                          Gate {gate.gate_number}. {gate.gate_name}
                        </Text>
                      </StackItem>
                      <StackItem>
                        <HStack gap={2} vAlign="center">
                          <Text
                            type="supporting"
                            color="secondary"
                            textWrap="nowrap">
                            {gate.llm_called ? 'LLM 호출' : 'LLM 0회'}
                          </Text>
                          <Badge
                            label={gate.status}
                            variant={gateStatusVariant(gate.status)}
                          />
                        </HStack>
                      </StackItem>
                    </HStack>
                    <Text type="supporting" color="secondary">
                      {gate.reason}
                    </Text>
                  </VStack>
                </Card>
              ))
            )}
          </VStack>
        )}

        {activeTab === 'ab' && (
          <VStack gap={3} id="panel-ab">
            {abResult == null ? (
              <Card variant="muted" padding={3}>
                <VStack gap={3}>
                  <VStack gap={1}>
                    <Heading level={3}>s06 개인화 A/B 비교</Heading>
                    <Text type="supporting" color="secondary">
                      동일한 단톡방 이벤트에 대해 프로필 A(대중교통 30분)와
                      프로필 B(자차·주차 필수)가 서로 다른 검증 장소를 제안하는지
                      비교합니다.
                    </Text>
                  </VStack>
                  <Button
                    label="s06 A/B 비교 실행"
                    variant="primary"
                    icon={<Icon icon={ArrowsRightLeftIcon} size="sm" />}
                    isLoading={isAbRunning}
                    onClick={onRunAb}
                  />
                </VStack>
              </Card>
            ) : (
              <VStack gap={3}>
                <AbSummaryCard
                  label="프로필 A · 대중교통 · 30분 이내"
                  result={abResult.profile_a}
                  variant="muted"
                />
                <AbSummaryCard
                  label="프로필 B · 자차 · 주차 필수"
                  result={abResult.profile_b}
                  variant="blue"
                />
              </VStack>
            )}
          </VStack>
        )}
      </Section>
    </Card>
  );
}
