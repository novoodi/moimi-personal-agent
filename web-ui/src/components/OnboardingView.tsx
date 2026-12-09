import {useState} from 'react';
import {
  Layout,
  LayoutContent,
  VStack,
  HStack,
  StackItem,
} from '@astryxdesign/core/Layout';
import {Toolbar} from '@astryxdesign/core/Toolbar';
import {Section} from '@astryxdesign/core/Section';
import {Card} from '@astryxdesign/core/Card';
import {Banner} from '@astryxdesign/core/Banner';
import {List, ListItem} from '@astryxdesign/core/List';
import {Stepper, Step} from '@astryxdesign/core/Stepper';
import {Heading, Text} from '@astryxdesign/core/Text';
import {Button} from '@astryxdesign/core/Button';
import {Token} from '@astryxdesign/core/Token';
import {Divider} from '@astryxdesign/core/Divider';
import {Icon} from '@astryxdesign/core/Icon';
import {
  BoltIcon,
  UserCircleIcon,
  ArrowRightIcon,
  ArrowLeftIcon,
  SunIcon,
  MoonIcon,
  CheckCircleIcon,
  ShieldCheckIcon,
  ChatBubbleLeftRightIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline';

interface OnboardingViewProps {
  colorMode: 'light' | 'dark';
  onToggleColorMode: () => void;
  onTryDemo: () => void;
  onStartPrivateRoom: () => void;
  onBrowseApp: () => void;
  isAuthenticated: boolean;
  userDisplayName?: string | null;
}

export function OnboardingView({
  colorMode,
  onToggleColorMode,
  onTryDemo,
  onStartPrivateRoom,
  onBrowseApp,
  isAuthenticated,
  userDisplayName,
}: OnboardingViewProps) {
  const [activeStep, setActiveStep] = useState(0);

  return (
    <Layout
      height="fill"
      header={
        <Section variant="section" padding={0} dividers={['bottom']}>
          <Toolbar
            label="모이미 온보딩 상단 도구 모음"
            size="sm"
            startContent={
              <HStack gap={2} vAlign="center">
                <Icon icon={SparklesIcon} size="md" color="accent" />
                <VStack gap={0}>
                  <Heading level={2} accessibilityLevel={1}>
                    모이미
                  </Heading>
                  <Text type="supporting" color="secondary">
                    약속·날씨·장소를 알아서 챙겨주는 모임 톡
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
                  label="바로 시작"
                  variant="ghost"
                  size="sm"
                  icon={<Icon icon={ArrowRightIcon} size="sm" />}
                  onClick={onBrowseApp}
                />
              </HStack>
            }
          />
        </Section>
      }
      content={
        <LayoutContent
          role="main"
          label="모이미 앱 소개 및 시작 가이드"
          padding={6}
          isScrollable>
          <VStack width="100%" hAlign="center">
            <VStack width="100%" maxWidth={880} gap={6}>
              <Card variant="blue" padding={6}>
                <VStack gap={4}>
                  <HStack gap={2} wrap="wrap">
                    <Token label="선제형 모임 AI 비서" size="sm" color="blue" />
                    <Token label="잡담엔 LLM 0회 침묵" size="sm" color="green" />
                    <Token label="승인 후에만 반영" size="sm" color="purple" />
                  </HStack>

                  <VStack gap={2}>
                    <Heading level={1}>
                      약속 잡을 때 날씨·폐업·일정 충돌, 모이미가 먼저 챙겨드려요
                    </Heading>
                    <Text type="body" color="secondary">
                      단톡방 잡담엔 조용히 침묵하고, 호우·식당 휴무·내 일정 충돌이
                      생겼을 때만 검증된 대안 장소와 공지 초안을 준비합니다. 실제
                      일정 변경과 공지 발송은 내가 승인할 때만 실행됩니다.
                    </Text>
                  </VStack>

                  <HStack gap={2} wrap="wrap">
                    <Button
                      label="호우 예보 대응 바로 체험"
                      variant="primary"
                      icon={<Icon icon={BoltIcon} size="sm" />}
                      onClick={onTryDemo}
                    />
                    <Button
                      label={
                        isAuthenticated
                          ? `${userDisplayName ?? '내'} 모임방 만들기`
                          : '로그인하고 비공개 방 만들기'
                      }
                      variant="secondary"
                      icon={<Icon icon={UserCircleIcon} size="sm" />}
                      onClick={onStartPrivateRoom}
                    />
                    <Button
                      label="채팅방 먼저 둘러보기"
                      variant="ghost"
                      icon={<Icon icon={ArrowRightIcon} size="sm" />}
                      onClick={onBrowseApp}
                    />
                  </HStack>
                </VStack>
              </Card>

              <VStack gap={3}>
                <Heading level={2}>모이미가 동작하는 3단계</Heading>
                <Stepper
                  activeStep={activeStep}
                  onStepClick={setActiveStep}
                  label="모이미 3단계 동작 안내">
                  <Step
                    step={0}
                    label="잡담엔 조용히 침묵"
                    description="단톡방·날씨·일정 변화를 지켜보다가 꼭 필요할 때만 반응"
                  />
                  <Step
                    step={1}
                    label="검증된 대안 먼저 준비"
                    description="실제 영업 여부·이동시간·내 취향을 반영한 장소와 공지 초안"
                  />
                  <Step
                    step={2}
                    label="내 승인 후에만 반영"
                    description="승인 전엔 변경 0건, 거절 사유는 내 취향으로 자동 학습"
                  />
                </Stepper>

                <Card variant="muted" padding={4}>
                  <VStack gap={3}>
                    {activeStep === 0 && (
                      <>
                        <HStack gap={2} vAlign="center" wrap="wrap">
                          <Token label="Gate 1~3 사전 차단" size="sm" color="green" />
                          <Text type="label" weight="semibold">
                            새 정보가 없거나 잡담이면 LLM을 호출하지 않습니다
                          </Text>
                        </HStack>
                        <Banner
                          status="info"
                          title='"ㅋㅋㅋㅋ ㅇㅋ", 이미 확정된 모임 질문, 단순 링크 공유'
                          description="불필요한 알림 없이 조용히 침묵(LLM 0회)하고, 원문 속 프롬프트 인젝션도 사전 차단합니다."
                          collapsible={false}
                        />
                      </>
                    )}

                    {activeStep === 1 && (
                      <>
                        <HStack gap={2} vAlign="center" wrap="wrap">
                          <Token label="Deep Agents + 3중 검증" size="sm" color="blue" />
                          <Text type="label" weight="semibold">
                            문제가 감지되면 3종 대안 패키지를 미리 준비합니다
                          </Text>
                        </HStack>
                        <List density="compact" edge="outset" hasDividers>
                          <ListItem
                            label="Before / After 일정 비교표"
                            description={
                              <Text type="supporting" color="secondary">
                                예: 호우 80% 예보 시 여의도 한강공원 → 여의도 더현대
                                실내 다이닝(OPEN · 12분)
                              </Text>
                            }
                          />
                          <ListItem
                            label="실제 영업·이동시간·내 취향 반영"
                            description={
                              <Text type="supporting" color="secondary">
                                폐업 장소는 걸러내고, 내 고정 일정(+30분 이동 버퍼)과
                                싫어요 조건을 자동 검사합니다.
                              </Text>
                            }
                          />
                        </List>
                      </>
                    )}

                    {activeStep === 2 && (
                      <>
                        <HStack gap={2} vAlign="center" wrap="wrap">
                          <Token label="HITL 승인 게이트" size="sm" color="purple" />
                          <Text type="label" weight="semibold">
                            승인·수정·거절 버튼으로 최종 결정을 통제합니다
                          </Text>
                        </HStack>
                        <Banner
                          status="success"
                          title="승인 시 일정 확정 + 단톡방 공지 자동 발송"
                          description="거절하면서 '시끄러운 이자카야는 싫어요'를 남기면 내 취향에 자동 학습되어 다음 추천부터 즉시 반영됩니다."
                          collapsible={false}
                        />
                      </>
                    )}

                    <HStack gap={2} hAlign="between" vAlign="center">
                      <Button
                        label="이전"
                        variant="ghost"
                        size="sm"
                        isDisabled={activeStep === 0}
                        icon={<Icon icon={ArrowLeftIcon} size="sm" />}
                        onClick={() => setActiveStep(prev => Math.max(0, prev - 1))}
                      />
                      <StackItem>
                        <Text type="supporting" color="secondary">
                          {activeStep + 1} / 3 단계
                        </Text>
                      </StackItem>
                      {activeStep < 2 ? (
                        <Button
                          label="다음"
                          variant="secondary"
                          size="sm"
                          icon={<Icon icon={ArrowRightIcon} size="sm" />}
                          onClick={() =>
                            setActiveStep(prev => Math.min(2, prev + 1))
                          }
                        />
                      ) : (
                        <Button
                          label="바로 체험하기"
                          variant="primary"
                          size="sm"
                          icon={<Icon icon={BoltIcon} size="sm" />}
                          onClick={onTryDemo}
                        />
                      )}
                    </HStack>
                  </VStack>
                </Card>
              </VStack>

              <Divider />

              <VStack gap={2}>
                <Heading level={3}>이 앱에서 바로 해볼 수 있는 것</Heading>
                <List density="balanced" edge="outset" hasDividers>
                  <ListItem
                    startContent={
                      <Icon icon={CheckCircleIcon} size="md" color="accent" />
                    }
                    label="로그인 없이 6가지 데모 시나리오 즉시 체험"
                    description={
                      <Text type="supporting" color="secondary">
                        호우 예보 대응(s01), 잡담·인젝션 침묵(s03), 거절 후 재학습(s05),
                        대중교통 vs 자차 A/B 비교(s06)를 클릭 한 번으로 실행할 수 있어요.
                      </Text>
                    }
                  />
                  <ListItem
                    startContent={
                      <Icon
                        icon={ChatBubbleLeftRightIcon}
                        size="md"
                        color="accent"
                      />
                    }
                    label="초대 전용 비공개 모임방 생성 및 실시간 대화"
                    description={
                      <Text type="supporting" color="secondary">
                        카카오·간편 로그인 후 새 모임방을 만들면 초대 링크(?join=)를
                        받은 친구만 들어와 실시간으로 약속을 조율할 수 있어요.
                      </Text>
                    }
                  />
                  <ListItem
                    startContent={
                      <Icon icon={ShieldCheckIcon} size="md" color="accent" />
                    }
                    label="AI 분석 패널은 궁금할 때만 열어보기"
                    description={
                      <Text type="supporting" color="secondary">
                        평소엔 깔끔한 모임 메신저처럼 쓰고, 상단 &apos;AI 분석&apos;
                        버튼을 누르면 6단 관문 통과 로그와 원문 근거를 확인할 수 있어요.
                      </Text>
                    }
                  />
                </List>
              </VStack>
            </VStack>
          </VStack>
        </LayoutContent>
      }
    />
  );
}
