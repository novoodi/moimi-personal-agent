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
import {Banner} from '@astryxdesign/core/Banner';
import {Card} from '@astryxdesign/core/Card';
import {ClickableCard} from '@astryxdesign/core/ClickableCard';
import {Section} from '@astryxdesign/core/Section';
import {Timestamp} from '@astryxdesign/core/Timestamp';
import {Button} from '@astryxdesign/core/Button';
import {Badge, type BadgeProps} from '@astryxdesign/core/Badge';
import {Token} from '@astryxdesign/core/Token';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Selector} from '@astryxdesign/core/Selector';
import {Icon} from '@astryxdesign/core/Icon';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {Toolbar} from '@astryxdesign/core/Toolbar';
import {useResizable, ResizeHandle} from '@astryxdesign/core/Resizable';
import {rtlStyles} from '@astryxdesign/core/utils';
import {useToast} from '@astryxdesign/core/Toast';
import {useClipboard} from '@astryxdesign/core/hooks';
import {VisuallyHidden} from '@astryxdesign/core/VisuallyHidden';
import {
  Bars3Icon,
  SunIcon,
  MoonIcon,
  BoltIcon,
  ArrowPathIcon,
  ShieldCheckIcon,
  ChevronRightIcon,
  CheckIcon,
  PencilSquareIcon,
  NoSymbolIcon,
  LinkIcon,
  TrashIcon,
  CloudIcon,
  UserCircleIcon,
  ArrowRightStartOnRectangleIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline';
import {themes, defaultThemeSlug} from './astryx-themes';
import {
  addFixedSchedule,
  createRoom,
  deleteFixedSchedule,
  deleteRoom,
  fetchAuthMe,
  fetchRooms,
  joinRoomByInvite,
  logoutAccount,
  resetChatRoom,
  runAbTest,
  runLiveWeatherCheck,
  runScenario,
  sendChatMessage,
  submitHitl,
  updateAccountProfile,
  updateRoomProfile,
  type CreateRoomParams,
} from './api';
import type {
  AbTestResult,
  AuthUser,
  CalendarEventItem,
  FinalStatus,
  HitlDecision,
  ProfileVariant,
  ScenarioItem,
  ScenarioRunResult,
  TransportMode,
} from './types';
import {ScenarioSidebar} from './components/ScenarioSidebar';
import {InspectorPanel, type InspectorTab} from './components/InspectorPanel';
import {CreateRoomDialog} from './components/CreateRoomDialog';
import {FixedScheduleDialog} from './components/FixedScheduleDialog';
import {AuthDialog} from './components/AuthDialog';
import {ProfileSettingsDialog} from './components/ProfileSettingsDialog';
import {OnboardingView} from './components/OnboardingView';

const MOBILE_MAX_WIDTH = 767;
const ONBOARDING_SEEN_KEY = 'moimi_onboarding_seen_v1';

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

function statusBadgeVariant(status: FinalStatus): BadgeProps['variant'] {
  if (status === 'APPROVED' || status === 'DIGEST_READY') return 'success';
  if (status === 'PENDING_APPROVAL' || status === 'EDITED') return 'warning';
  if (status === 'REJECTED' || status === 'FAILED') return 'error';
  return 'neutral';
}

function placeTokenColor(
  status: 'OPEN' | 'CLOSED' | 'UNKNOWN',
): 'green' | 'red' | 'orange' {
  if (status === 'OPEN') return 'green';
  if (status === 'CLOSED') return 'red';
  return 'orange';
}

function placeStatusLabel(status: 'OPEN' | 'CLOSED' | 'UNKNOWN'): string {
  if (status === 'OPEN') return '영업 중';
  if (status === 'CLOSED') return '휴무';
  return '확인 필요';
}

function MoimiConsole({
  colorMode,
  onToggleColorMode,
}: {
  colorMode: 'light' | 'dark';
  onToggleColorMode: () => void;
}) {
  const showToast = useToast();
  const {copy} = useClipboard({announce: '초대 링크가 복사되었습니다'});

  const [scenarios, setScenarios] = useState<ScenarioItem[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [profileVariant, setProfileVariant] =
    useState<ProfileVariant>('default');
  const [prefsText, setPrefsText] = useState('');
  const [maxTravelMinutes, setMaxTravelMinutes] = useState('30');
  const [transportMode, setTransportMode] = useState<TransportMode>('transit');
  const [currentSender, setCurrentSender] = useState('김정현');

  const [runResult, setRunResult] = useState<ScenarioRunResult | null>(null);
  const [abResult, setAbResult] = useState<AbTestResult | null>(null);
  const [liveInput, setLiveInput] = useState('');
  const [inlineHitlNote, setInlineHitlNote] = useState('');
  const [hasTriggeredPreset, setHasTriggeredPreset] = useState(false);

  const [onlineCount, setOnlineCount] = useState(1);
  const [onlineUsers, setOnlineUsers] = useState<string[]>([]);

  const [isLoadingScenarios, setIsLoadingScenarios] = useState(true);
  const [isRunning, setIsRunning] = useState(false);
  const [isHitlSubmitting, setIsHitlSubmitting] = useState(false);
  const [isAbRunning, setIsAbRunning] = useState(false);
  const [isSavingProfile, setIsSavingProfile] = useState(false);
  const [isCreateRoomOpen, setIsCreateRoomOpen] = useState(false);
  const [isCreatingRoom, setIsCreatingRoom] = useState(false);
  const [isFixedScheduleOpen, setIsFixedScheduleOpen] = useState(false);
  const [isUpdatingSchedule, setIsUpdatingSchedule] = useState(false);
  const [isCheckingLive, setIsCheckingLive] = useState(false);

  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [googleOAuthEnabled, setGoogleOAuthEnabled] = useState(false);
  const [kakaoOAuthEnabled, setKakaoOAuthEnabled] = useState(false);
  const [isAuthOpen, setIsAuthOpen] = useState(false);
  const [authSubtitle, setAuthSubtitle] = useState<string | undefined>(
    undefined,
  );
  const [pendingInviteToken, setPendingInviteToken] = useState<string | null>(
    null,
  );
  const [pendingActionAfterAuth, setPendingActionAfterAuth] = useState<
    'create_room' | null
  >(null);

  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [isArtifactOpen, setIsArtifactOpen] = useState(false);
  const [isArtifactDialogOpen, setIsArtifactDialogOpen] = useState(false);
  const [isProfileDialogOpen, setIsProfileDialogOpen] = useState(false);
  const [profileNickname, setProfileNickname] = useState('');
  const [inspectorTab, setInspectorTab] =
    useState<InspectorTab>('deliverables');
  const [showOnboarding, setShowOnboarding] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    const params = new URLSearchParams(window.location.search);
    if (params.get('join') || params.get('room')) return false;
    try {
      return window.localStorage.getItem(ONBOARDING_SEEN_KEY) !== '1';
    } catch {
      return true;
    }
  });

  const rootRef = useRef<HTMLElement>(null);
  const artifactResize = useResizable({
    defaultSize: 440,
    minSize: 360,
    maxSize: 800,
    autoSaveId: 'moimi-proactive-inspector',
  });

  const activeScenario =
    scenarios.find(s => s.scenario_id === activeId) ?? null;

  const hydrateRoomState = (
    sc: ScenarioItem,
    resetTransient: boolean,
    signedUser?: AuthUser | null,
  ) => {
    setActiveId(sc.scenario_id);
    if (resetTransient) {
      setProfileVariant('default');
      setHasTriggeredPreset(false);
      setInlineHitlNote('');
    }
    setPrefsText((sc.user_profile.preferences || []).join('\n'));
    setMaxTravelMinutes(String(sc.user_profile.max_travel_minutes || 30));
    setTransportMode(sc.user_profile.transport_mode || 'transit');
    setRunResult(sc.latest_run ?? null);
    if (resetTransient) {
      const participants = sc.participants ?? [];
      const activeUser = signedUser !== undefined ? signedUser : authUser;
      setCurrentSender(
        activeUser?.display_name ??
          participants[0] ??
          sc.user_profile.name ??
          '김정현',
      );
      setInspectorTab('deliverables');
    }
  };

  const applyScenarioSelection = (sc: ScenarioItem) => {
    hydrateRoomState(sc, true);
  };

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams(window.location.search);
    const invitedRoom = params.get('room');
    const invitedAs = params.get('as');
    const joinToken = params.get('join');

    Promise.all([fetchAuthMe(), fetchRooms()])
      .then(async ([authState, initialRooms]) => {
        if (!active) return;
        setAuthUser(authState.user);
        setProfileNickname(authState.user?.display_name ?? '');
        setGoogleOAuthEnabled(authState.oauth.google_enabled);
        setKakaoOAuthEnabled(Boolean(authState.oauth.kakao_enabled));
        if (authState.authenticated) {
          try {
            window.localStorage.setItem(ONBOARDING_SEEN_KEY, '1');
          } catch {
            // Ignore storage errors
          }
          setShowOnboarding(false);
        }

        let roomsList = initialRooms;
        let selectedRoom: ScenarioItem | null = null;

        if (joinToken) {
          if (authState.authenticated) {
            try {
              const joined = await joinRoomByInvite(joinToken);
              roomsList = await fetchRooms();
              selectedRoom = joined;
              window.history.replaceState({}, '', '/');
              showToast({
                body: `'${joined.room_name ?? joined.title}' 비공개 모임방에 참여했습니다.`,
                uniqueID: 'join-done',
              });
            } catch (err) {
              showToast({
                type: 'error',
                body: `초대 링크 참여 실패: ${err instanceof Error ? err.message : String(err)}`,
                uniqueID: 'join-error',
              });
            }
          } else {
            setPendingInviteToken(joinToken);
            setAuthSubtitle(
              '초대받은 비공개 모임방에 입장하려면 로그인하거나 3초 만에 간편 가입하세요.',
            );
            setIsAuthOpen(true);
          }
        }

        if (!active) return;
        setScenarios(roomsList);
        if (roomsList.length > 0) {
          const target =
            selectedRoom ??
            (invitedRoom
              ? roomsList.find(r => r.scenario_id === invitedRoom)
              : null) ??
            roomsList[0];
          hydrateRoomState(target, true, authState.user);
          if (invitedAs && !authState.authenticated) {
            setCurrentSender(invitedAs);
          }
        }
      })
      .catch(err => {
        if (!active) return;
        showToast({
          type: 'error',
          body: `채팅방 목록 로드 실패: ${err instanceof Error ? err.message : String(err)}`,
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

  // Real-time WebSocket connection for multi-user room sync & presence
  useEffect(() => {
    if (!activeId) return;
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/rooms/${encodeURIComponent(activeId)}?user=${encodeURIComponent(currentSender)}`;
    const ws = new WebSocket(wsUrl);

    ws.onmessage = event => {
      try {
        const data = JSON.parse(String(event.data)) as {
          type?: string;
          online_count?: number;
          online_users?: string[];
          room?: ScenarioItem;
        };
        if (data.type === 'presence') {
          setOnlineCount(data.online_count ?? 1);
          setOnlineUsers(data.online_users ?? []);
        } else if (data.type === 'room_updated' && data.room) {
          const updatedRoom = data.room;
          setScenarios(prev =>
            prev.map(r =>
              r.scenario_id === updatedRoom.scenario_id ? updatedRoom : r,
            ),
          );
          setRunResult(updatedRoom.latest_run ?? null);
          setPrefsText((updatedRoom.user_profile.preferences || []).join('\n'));
          setMaxTravelMinutes(
            String(updatedRoom.user_profile.max_travel_minutes || 30),
          );
          setTransportMode(
            updatedRoom.user_profile.transport_mode || 'transit',
          );
        }
      } catch {
        // Ignore malformed websocket frames
      }
    };

    const timer = window.setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send('ping');
      }
    }, 25000);

    return () => {
      window.clearInterval(timer);
      ws.close();
    };
  }, [activeId, currentSender, authUser?.user_id]);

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

  const parsedProfileParams = () => {
    const prefs = prefsText
      .split('\n')
      .map(s => s.trim())
      .filter(Boolean);
    const parsedMinutes = parseInt(maxTravelMinutes || '30', 10);
    return {
      custom_preferences: profileVariant === 'default' ? prefs : null,
      custom_max_travel_minutes: Number.isNaN(parsedMinutes)
        ? 30
        : parsedMinutes,
      custom_transport_mode: transportMode,
    };
  };

  const refreshRooms = async (selectId?: string) => {
    const list = await fetchRooms();
    setScenarios(list);
    const targetId = selectId ?? activeId;
    if (targetId) {
      const found = list.find(r => r.scenario_id === targetId);
      if (found) {
        setRunResult(found.latest_run ?? null);
      }
    }
  };

  const dismissOnboarding = () => {
    try {
      window.localStorage.setItem(ONBOARDING_SEEN_KEY, '1');
    } catch {
      // Ignore storage errors
    }
    setShowOnboarding(false);
  };

  const triggerPresetScenario = async (overrideScenario?: ScenarioItem) => {
    const targetId = overrideScenario?.scenario_id ?? activeId;
    if (!targetId) return;
    setIsRunning(true);
    setHasTriggeredPreset(true);
    setInlineHitlNote('');
    try {
      const prof = overrideScenario
        ? {
            custom_preferences: overrideScenario.user_profile.preferences || [],
            custom_max_travel_minutes:
              overrideScenario.user_profile.max_travel_minutes || 30,
            custom_transport_mode:
              overrideScenario.user_profile.transport_mode || 'transit',
          }
        : parsedProfileParams();
      const result = await runScenario({
        scenario_id: targetId,
        profile_variant: overrideScenario ? 'default' : profileVariant,
        ...prof,
      });
      setRunResult(result);
      await refreshRooms(targetId);
    } catch (err) {
      showToast({
        type: 'error',
        body: `시나리오 트리거 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'run-error',
      });
    } finally {
      setIsRunning(false);
    }
  };

  const handleOnboardingTryDemo = () => {
    dismissOnboarding();
    const target =
      scenarios.find(s => s.scenario_id === 's01_rain_outdoor_urgent') ??
      scenarios[0];
    if (target) {
      hydrateRoomState(target, true);
      void triggerPresetScenario(target);
    }
  };

  const handleOnboardingStartPrivateRoom = () => {
    dismissOnboarding();
    if (!authUser) {
      setPendingActionAfterAuth('create_room');
      setAuthSubtitle(
        '나만의 비공개 모임방을 만들려면 먼저 로그인하거나 간편 가입하세요.',
      );
      setIsAuthOpen(true);
      return;
    }
    setIsCreateRoomOpen(true);
  };

  const handleLiveSubmit = async (value: string) => {
    const trimmed = value.trim();
    if (!trimmed || !activeScenario) return;
    setLiveInput('');
    setInlineHitlNote('');
    setIsRunning(true);

    try {
      const prof = parsedProfileParams();
      const result = await sendChatMessage({
        scenario_id: activeScenario.scenario_id,
        sender: currentSender,
        text: trimmed,
        recent_messages: activeScenario.messages.map(m => ({
          id: m.id,
          sender: m.sender,
          timestamp: m.timestamp,
          text: m.text,
        })),
        profile_variant: profileVariant,
        ...prof,
      });
      setRunResult(result);
      await refreshRooms(activeScenario.scenario_id);
    } catch (err) {
      showToast({
        type: 'error',
        body: `메시지 전송 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'chat-send-error',
      });
    } finally {
      setIsRunning(false);
    }
  };

  const handleResetRoom = async () => {
    if (!activeScenario) return;
    try {
      await resetChatRoom(activeScenario.scenario_id);
      const list = await fetchRooms();
      setScenarios(list);
      const resetTarget = list.find(
        r => r.scenario_id === activeScenario.scenario_id,
      );
      if (resetTarget) {
        applyScenarioSelection(resetTarget);
      }
      showToast({
        body: `'${activeScenario.room_name ?? activeScenario.title}' 대화가 초기화되었습니다.`,
        uniqueID: 'reset-done',
      });
    } catch (err) {
      showToast({
        type: 'error',
        body: `초기화 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'reset-error',
      });
    }
  };

  const handleCreateRoom = async (params: CreateRoomParams) => {
    setIsCreatingRoom(true);
    try {
      const created = await createRoom(params);
      const list = await fetchRooms();
      setScenarios(list);
      setIsCreateRoomOpen(false);
      applyScenarioSelection(created);
      showToast({
        body: `'${created.room_name ?? created.title}' 모임방이 생성되었습니다.`,
        uniqueID: 'create-room-done',
      });
    } catch (err) {
      showToast({
        type: 'error',
        body: `모임방 생성 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'create-room-error',
      });
    } finally {
      setIsCreatingRoom(false);
    }
  };

  const handleDeleteRoom = async () => {
    if (!activeScenario || activeScenario.is_preset !== false) return;
    try {
      await deleteRoom(activeScenario.scenario_id);
      const list = await fetchRooms();
      setScenarios(list);
      if (list.length > 0) {
        applyScenarioSelection(list[0]);
      }
      showToast({
        body: '사용자 생성 모임방이 삭제되었습니다.',
        uniqueID: 'delete-room-done',
      });
    } catch (err) {
      showToast({
        type: 'error',
        body: `삭제 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'delete-room-error',
      });
    }
  };

  const handleSaveProfile = async () => {
    setIsSavingProfile(true);
    try {
      let updatedUser = authUser;
      const trimmedNick = profileNickname.trim();
      if (authUser && trimmedNick && trimmedNick !== authUser.display_name) {
        const res = await updateAccountProfile({display_name: trimmedNick});
        updatedUser = res.user;
        setAuthUser(res.user);
        setCurrentSender(res.user.display_name);
        setProfileNickname(res.user.display_name);
      }
      if (activeScenario && profileVariant === 'default') {
        const prof = parsedProfileParams();
        await updateRoomProfile(activeScenario.scenario_id, {
          preferences: prof.custom_preferences ?? [],
          max_travel_minutes: prof.custom_max_travel_minutes,
          transport_mode: prof.custom_transport_mode,
        });
      }
      if (updatedUser || activeScenario) {
        await refreshRooms(activeScenario?.scenario_id);
      }
      setIsProfileDialogOpen(false);
      showToast({
        body: '프로필과 모임 취향이 저장되었습니다.',
        uniqueID: 'save-profile-done',
      });
    } catch (err) {
      showToast({
        type: 'error',
        body: `프로필 저장 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'save-profile-error',
      });
    } finally {
      setIsSavingProfile(false);
    }
  };

  const handleAddFixedSchedule = async (item: {
    title: string;
    date: string;
    start_time: string;
    end_time: string;
    location: string;
  }) => {
    if (!activeScenario) return;
    setIsUpdatingSchedule(true);
    try {
      await addFixedSchedule(activeScenario.scenario_id, item);
      await refreshRooms(activeScenario.scenario_id);
      showToast({
        body: `고정 일정 '${item.title}'이 추가되었습니다.`,
        uniqueID: 'add-fs-done',
      });
    } finally {
      setIsUpdatingSchedule(false);
    }
  };

  const handleDeleteFixedSchedule = async (eventId: string) => {
    if (!activeScenario) return;
    setIsUpdatingSchedule(true);
    try {
      await deleteFixedSchedule(activeScenario.scenario_id, eventId);
      await refreshRooms(activeScenario.scenario_id);
    } finally {
      setIsUpdatingSchedule(false);
    }
  };

  const handleCopyInviteLink = () => {
    if (!activeScenario) return;
    const isPrivate = activeScenario.is_preset === false && activeScenario.invite_token;
    const guestName =
      (activeScenario.participants ?? []).find(p => p !== currentSender) ??
      '친구';
    const url = isPrivate
      ? `${window.location.origin}/?join=${encodeURIComponent(activeScenario.invite_token ?? '')}`
      : `${window.location.origin}/?room=${encodeURIComponent(activeScenario.scenario_id)}&as=${encodeURIComponent(guestName)}`;
    void copy(url).then(ok => {
      showToast({
        body: ok
          ? isPrivate
            ? '비공개 초대 링크 복사 완료 — 이 링크로 로그인한 친구만 입장할 수 있습니다'
            : `데모 초대 링크 복사 완료 (${guestName} 역할로 새 탭에서 열어보세요)`
          : '초대 링크 복사에 실패했습니다.',
        uniqueID: 'invite-copy',
      });
    });
  };

  const handleOpenCreateRoom = () => {
    if (!authUser) {
      setPendingActionAfterAuth('create_room');
      setAuthSubtitle(
        '나만의 비공개 모임방을 만들려면 먼저 로그인하거나 간편 가입하세요.',
      );
      setIsAuthOpen(true);
      return;
    }
    setIsCreateRoomOpen(true);
  };

  const handleAuthenticated = async (user: AuthUser) => {
    setAuthUser(user);
    setProfileNickname(user.display_name);
    setCurrentSender(user.display_name);
    setIsAuthOpen(false);
    setAuthSubtitle(undefined);

    if (pendingInviteToken) {
      const tok = pendingInviteToken;
      setPendingInviteToken(null);
      try {
        const joined = await joinRoomByInvite(tok);
        const list = await fetchRooms();
        setScenarios(list);
        hydrateRoomState(joined, true, user);
        window.history.replaceState({}, '', '/');
        showToast({
          body: `'${joined.room_name ?? joined.title}' 비공개 모임방에 참여했습니다.`,
          uniqueID: 'join-after-auth',
        });
        return;
      } catch (err) {
        showToast({
          type: 'error',
          body: `초대 링크 참여 실패: ${err instanceof Error ? err.message : String(err)}`,
          uniqueID: 'join-auth-error',
        });
      }
    }

    const list = await fetchRooms();
    setScenarios(list);
    if (pendingActionAfterAuth === 'create_room') {
      setPendingActionAfterAuth(null);
      setIsCreateRoomOpen(true);
    } else {
      showToast({
        body: `${user.display_name}님으로 로그인했습니다.`,
        uniqueID: 'login-done',
      });
    }
  };

  const handleLogout = async () => {
    await logoutAccount();
    setAuthUser(null);
    const list = await fetchRooms();
    setScenarios(list);
    if (list.length > 0) {
      hydrateRoomState(list[0], true, null);
    }
    showToast({
      body: '로그아웃되었습니다. 비공개 모임방이 목록에서 숨겨졌습니다.',
      uniqueID: 'logout-done',
    });
  };

  const handleHitlDecision = async (decision: HitlDecision, note: string) => {
    if (!runResult || !activeScenario) return;
    setIsHitlSubmitting(true);
    try {
      const updated = await submitHitl({
        run_id: runResult.run_id,
        decision,
        note: note.trim(),
        edited_start: decision === 'edit' ? '19:30' : null,
      });
      setRunResult(updated);
      if (
        updated.updated_preferences &&
        updated.updated_preferences.length > 0
      ) {
        setPrefsText(updated.updated_preferences.join('\n'));
      }
      await refreshRooms(activeScenario.scenario_id);

      showToast({
        body:
          decision === 'approve'
            ? '모임 일정 및 단톡방 공지가 승인 반영되었습니다.'
            : decision === 'edit'
              ? '19:30으로 수정 반영되었습니다.'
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

  const handleLiveWeatherCheck = async () => {
    if (!activeScenario) return;
    setIsCheckingLive(true);
    try {
      const res = await runLiveWeatherCheck(activeScenario.scenario_id);
      setRunResult(res.run_result);
      await refreshRooms(activeScenario.scenario_id);
      const summary =
        res.weather && typeof res.weather.summary === 'string'
          ? res.weather.summary
          : '예보 범위 초과 또는 확인 불가(UNKNOWN)';
      showToast({
        body: `실시간 Open-Meteo 조회: ${summary}`,
        uniqueID: 'live-weather-done',
      });
    } catch (err) {
      showToast({
        type: 'error',
        body: `실시간 날씨 점검 실패: ${err instanceof Error ? err.message : String(err)}`,
        uniqueID: 'live-weather-error',
      });
    } finally {
      setIsCheckingLive(false);
    }
  };

  const pkg = runResult?.prepared_package;
  const lastGate = runResult?.gates[runResult.gates.length - 1];
  const roomName =
    activeScenario?.room_name ?? activeScenario?.title ?? '모이미';
  const participants = activeScenario?.participants ?? [];
  const senderChoices = Array.from(
    new Set([currentSender, ...participants, '김정현', '친구']),
  ).map(name => ({value: name, label: name}));
  const isPrivateRoom = activeScenario?.is_preset === false;
  const isLockedRoom = activeScenario?.room_status === 'CONFIRMED_LOCKED';
  const activeSchedule: CalendarEventItem | null =
    activeScenario?.calendar_events[0] ?? null;
  const isScheduleConfirmed = activeSchedule?.status === 'CONFIRMED';

  if (showOnboarding) {
    return (
      <VStack ref={rootRef} style={rootStyle}>
        <style>{AI_CHAT_CSS}</style>
        <OnboardingView
          colorMode={colorMode}
          onToggleColorMode={onToggleColorMode}
          onTryDemo={handleOnboardingTryDemo}
          onStartPrivateRoom={handleOnboardingStartPrivateRoom}
          onBrowseApp={dismissOnboarding}
          isAuthenticated={Boolean(authUser)}
          userDisplayName={authUser?.display_name}
        />
      </VStack>
    );
  }

  return (
    <VStack ref={rootRef} style={rootStyle}>
      <style>{AI_CHAT_CSS}</style>
      <Layout
        height="fill"
        header={
          <Section variant="section" padding={0} dividers={['bottom']}>
            <Toolbar
              label="모이미 앱 상단 도구 모음"
              size="sm"
              startContent={
                <HStack gap={2} vAlign="center">
                  <Button
                    label="채팅방 목록 토글"
                    variant="ghost"
                    isIconOnly
                    icon={<Icon icon={Bars3Icon} size="sm" />}
                    onClick={() => setIsSidebarOpen(prev => !prev)}
                  />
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
                  {authUser ? (
                    <HStack gap={1} vAlign="center">
                      <Button
                        label={authUser.display_name}
                        variant="secondary"
                        size="sm"
                        icon={<Icon icon={UserCircleIcon} size="sm" />}
                        onClick={() => {
                          setProfileNickname(authUser.display_name);
                          setIsProfileDialogOpen(true);
                        }}
                      />
                      <Button
                        label="로그아웃"
                        variant="ghost"
                        size="sm"
                        isIconOnly
                        icon={
                          <Icon
                            icon={ArrowRightStartOnRectangleIcon}
                            size="sm"
                          />
                        }
                        onClick={() => void handleLogout()}
                      />
                    </HStack>
                  ) : (
                    <Button
                      label="로그인"
                      variant="secondary"
                      size="sm"
                      icon={<Icon icon={UserCircleIcon} size="sm" />}
                      onClick={() => {
                        setAuthSubtitle(undefined);
                        setIsAuthOpen(true);
                      }}
                    />
                  )}
                  <Button
                    label="앱 소개"
                    variant="ghost"
                    size="sm"
                    icon={<Icon icon={SparklesIcon} size="sm" />}
                    onClick={() => setShowOnboarding(true)}
                  />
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
                    label={isArtifactOpen ? 'AI 분석 닫기' : 'AI 분석'}
                    variant={isArtifactOpen ? 'secondary' : 'ghost'}
                    size="sm"
                    icon={<Icon icon={ShieldCheckIcon} size="sm" />}
                    onClick={() => {
                      const width = rootRef.current?.offsetWidth ?? Infinity;
                      if (width <= MOBILE_MAX_WIDTH) {
                        setIsArtifactDialogOpen(prev => !prev);
                      } else {
                        setIsArtifactOpen(prev => !prev);
                      }
                    }}
                  />
                </HStack>
              }
            />
          </Section>
        }
        content={
          <LayoutContent role="main" padding={0}>
            <VisuallyHidden as="h1">모이미 선제형 모임 채팅 앱</VisuallyHidden>
            <HStack height="100%">
              {isSidebarOpen && (
                <ScenarioSidebar
                  scenarios={scenarios}
                  activeId={activeId}
                  authUser={authUser}
                  fixedScheduleCount={
                    activeScenario?.user_profile.fixed_schedules?.length ?? 0
                  }
                  onSelectScenario={applyScenarioSelection}
                  onOpenCreateRoom={handleOpenCreateRoom}
                  onOpenAuth={() => {
                    setAuthSubtitle(undefined);
                    setIsAuthOpen(true);
                  }}
                  onOpenProfileSettings={() => {
                    setProfileNickname(authUser?.display_name ?? '');
                    setIsProfileDialogOpen(true);
                  }}
                />
              )}

              <VStack
                style={chatColumnStyle}
                className={
                  isArtifactOpen ? 'ai-chat-column-beside-handle' : undefined
                }>
                {activeScenario && (
                  <Section variant="section" padding={0} dividers={['bottom']}>
                    <Toolbar
                      label="현재 채팅방 헤더"
                      size="sm"
                      startContent={
                        <HStack gap={2} vAlign="center">
                          <Avatar name={roomName} size="sm" />
                          <VStack gap={0}>
                            <HStack gap={2} vAlign="center" wrap="wrap">
                              <Heading level={3}>{roomName}</Heading>
                              {isPrivateRoom && (
                                <Token
                                  label="비공개"
                                  size="sm"
                                  color="purple"
                                />
                              )}
                              <Token
                                label={isLockedRoom ? '확정됨' : '조율 중'}
                                size="sm"
                                color={isLockedRoom ? 'gray' : 'blue'}
                              />
                              <Token
                                label={`${onlineCount}명 접속 중`}
                                size="sm"
                                color="green"
                                description={onlineUsers.join(', ')}
                              />
                            </HStack>
                            <Text type="supporting" color="secondary">
                              {participants.length > 0
                                ? `${participants.join(' · ')} (${participants.length}명)`
                                : activeScenario.room_id}
                            </Text>
                          </VStack>
                        </HStack>
                      }
                      endContent={
                        <HStack gap={1} vAlign="center">
                          {isPrivateRoom ? (
                            <>
                              <Button
                                label="초대 링크"
                                variant="primary"
                                size="sm"
                                icon={<Icon icon={LinkIcon} size="sm" />}
                                onClick={handleCopyInviteLink}
                              />
                              <Button
                                label="날씨 확인"
                                variant="secondary"
                                size="sm"
                                icon={<Icon icon={CloudIcon} size="sm" />}
                                isLoading={isCheckingLive}
                                isDisabled={isRunning || isAbRunning}
                                onClick={() => void handleLiveWeatherCheck()}
                              />
                              {(!activeScenario.owner_user_id ||
                                activeScenario.owner_user_id ===
                                  authUser?.user_id) && (
                                <Button
                                  label="모임방 삭제"
                                  variant="ghost"
                                  size="sm"
                                  isIconOnly
                                  icon={<Icon icon={TrashIcon} size="sm" />}
                                  isDisabled={isRunning}
                                  onClick={() => void handleDeleteRoom()}
                                />
                              )}
                            </>
                          ) : (
                            <>
                              <Button
                                label={
                                  activeScenario.trigger_label ??
                                  '시나리오 이벤트 수신'
                                }
                                variant="primary"
                                size="sm"
                                icon={<Icon icon={BoltIcon} size="sm" />}
                                isLoading={isRunning}
                                isDisabled={isAbRunning || isCheckingLive}
                                onClick={() => void triggerPresetScenario()}
                              />
                              <Button
                                label="실시간 날씨"
                                variant="secondary"
                                size="sm"
                                icon={<Icon icon={CloudIcon} size="sm" />}
                                isLoading={isCheckingLive}
                                isDisabled={isRunning || isAbRunning}
                                onClick={() => void handleLiveWeatherCheck()}
                              />
                              <Button
                                label="초대 링크"
                                variant="ghost"
                                size="sm"
                                icon={<Icon icon={LinkIcon} size="sm" />}
                                onClick={handleCopyInviteLink}
                              />
                              <Button
                                label="대화 초기화"
                                variant="ghost"
                                size="sm"
                                isIconOnly
                                icon={<Icon icon={ArrowPathIcon} size="sm" />}
                                isDisabled={isRunning}
                                onClick={() => void handleResetRoom()}
                              />
                            </>
                          )}
                        </HStack>
                      }
                    />
                  </Section>
                )}

                {activeSchedule && (
                  <Banner
                    container="section"
                    status={isScheduleConfirmed ? 'success' : 'info'}
                    title={`${activeSchedule.title} · ${activeSchedule.date} ${activeSchedule.start_time}~${activeSchedule.end_time}`}
                    description={`현재 장소: ${activeSchedule.location} (${isScheduleConfirmed ? '확정됨' : '조율 중'})`}
                    collapsible={false}
                  />
                )}

                <ChatLayout
                  density="balanced"
                  style={chatLayoutStyle}
                  composer={
                    <ChatComposer
                      value={liveInput}
                      onChange={setLiveInput}
                      onSubmit={value => void handleLiveSubmit(value)}
                      isDisabled={!activeId || isRunning}
                      placeholder={
                        activeScenario
                          ? isPrivateRoom && authUser
                            ? `${roomName}에 메시지 보내기...`
                            : `${currentSender}(으)로 ${roomName}에 메시지 보내기...`
                          : '채팅방을 불러오는 중...'
                      }
                      input={<ChatComposerInput />}
                      footerActions={
                        activeScenario ? (
                          isPrivateRoom && authUser ? (
                            <Text type="supporting" color="secondary">
                              모이미가 약속 변경이나 날씨 변수만 골라 조용히 챙겨드려요
                            </Text>
                          ) : (
                            <HStack gap={3} vAlign="center" wrap="wrap">
                              <Selector
                                label="발신자"
                                isLabelHidden
                                size="sm"
                                options={senderChoices}
                                value={currentSender}
                                onChange={val => setCurrentSender(val)}
                              />
                              <Text type="supporting" color="secondary">
                                발신자: {currentSender} · 잡담은 LLM 0회 침묵 ·
                                새로고침해도 대화 유지
                              </Text>
                            </HStack>
                          )
                        ) : null
                      }
                    />
                  }>
                  <ChatMessageList>
                    {isLoadingScenarios && (
                      <ChatSystemMessage>
                        모임 채팅방을 불러오는 중입니다...
                      </ChatSystemMessage>
                    )}

                    {activeScenario && (
                      <>
                        <ChatSystemMessage variant="divider">
                          {roomName} 대화 시작
                        </ChatSystemMessage>

                        {activeScenario.messages.map(msg => {
                          const isNotice = Boolean(msg.is_notice);
                          const isOwner = !isNotice && msg.sender === currentSender;
                          return (
                            <ChatMessage
                              key={msg.id}
                              sender={isOwner ? 'user' : 'assistant'}
                              avatar={
                                isOwner ? null : (
                                  <Avatar
                                    name={isNotice ? '모이미' : msg.sender}
                                    size="sm"
                                  />
                                )
                              }>
                              <ChatMessageBubble
                                variant={isNotice ? 'filled' : undefined}
                                name={
                                  isOwner ? null : (
                                    <Text
                                      type="supporting"
                                      weight="semibold"
                                      color="secondary">
                                      {isNotice
                                        ? '모이미 공지 발송 완료'
                                        : msg.sender}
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
                                    status={isOwner ? 'delivered' : undefined}
                                  />
                                }>
                                {msg.text}
                              </ChatMessageBubble>
                            </ChatMessage>
                          );
                        })}

                        {hasTriggeredPreset &&
                          activeScenario.events.map(ev => {
                            if (
                              ev.source !== 'chat' ||
                              !ev.sender ||
                              ev.sender === 'system'
                            ) {
                              return (
                                <ChatSystemMessage key={ev.event_id}>
                                  [{ev.source.toUpperCase()} 감지] {ev.text}
                                </ChatSystemMessage>
                              );
                            }
                            const isOwner = ev.sender === currentSender;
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
                      </>
                    )}

                    {isRunning && (
                      <ChatSystemMessage>
                        모이미가 상황을 확인하고 있습니다...
                      </ChatSystemMessage>
                    )}

                    {runResult &&
                      runResult.final_status === 'SILENT' &&
                      !isPrivateRoom && (
                        <ChatSystemMessage>
                          모이미 침묵 유지 (LLM {runResult.llm_call_count}회) —{' '}
                          {lastGate?.reason ?? '개입 불필요'}
                        </ChatSystemMessage>
                      )}

                    {runResult && runResult.final_status === 'DIGEST_READY' && (
                      <ChatMessage
                        sender="assistant"
                        avatar={<Avatar name="모이미" size="md" />}>
                        <ChatMessageBubble variant="filled">
                          <VStack gap={1}>
                            <Text type="label" weight="semibold">
                              {pkg?.headline ??
                                '정기 브리핑 큐에 적재되었습니다.'}
                            </Text>
                            <Text type="supporting" color="secondary">
                              {pkg?.notice_draft}
                            </Text>
                          </VStack>
                        </ChatMessageBubble>
                      </ChatMessage>
                    )}

                    {runResult &&
                      runResult.final_status !== 'SILENT' &&
                      runResult.final_status !== 'DIGEST_READY' && (
                        <ChatMessage
                          sender="assistant"
                          avatar={<Avatar name="모이미" size="md" />}>
                          {!isPrivateRoom && runResult.tool_calls.length > 0 && (
                            <ChatToolCalls
                              defaultIsExpanded={false}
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
                                {isPrivateRoom
                                  ? '모이미'
                                  : `모이미 선제 비서 (${runResult.llm_mode_used})`}
                              </Text>
                            }>
                            <VStack gap={2}>
                              <Text type="body" weight="semibold">
                                {pkg?.headline ||
                                  '선제 대응 패키지 준비가 완료되었습니다.'}
                              </Text>
                              {pkg?.schedule_diff && (
                                <Text type="supporting" color="secondary">
                                  일정 변경: {pkg.schedule_diff.before_summary}{' '}
                                  → {pkg.schedule_diff.after_summary}
                                </Text>
                              )}
                              {pkg?.recommended_places &&
                                pkg.recommended_places.length > 0 && (
                                  <HStack gap={2} vAlign="center" wrap="wrap">
                                    {pkg.recommended_places.map(place => (
                                      <Token
                                        key={place.name}
                                        label={
                                          isPrivateRoom
                                            ? `${place.name} · ${placeStatusLabel(place.status)} · ${place.travel_minutes}분`
                                            : `${place.name} (${place.status} · ${place.travel_minutes}분)`
                                        }
                                        size="sm"
                                        color={placeTokenColor(place.status)}
                                      />
                                    ))}
                                  </HStack>
                                )}
                            </VStack>
                          </ChatMessageBubble>

                          {runResult.final_status === 'PENDING_APPROVAL' && (
                            <ChatMessageBubble variant="ghost" width="100%">
                              <Card variant="blue" padding={3} maxWidth={480}>
                                <VStack gap={2}>
                                  <HStack
                                    gap={2}
                                    vAlign="center"
                                    width="100%">
                                    <StackItem size="fill">
                                      <Text type="label" weight="semibold">
                                        일정 변경 및 공지를 반영할까요?
                                      </Text>
                                    </StackItem>
                                    <Badge
                                      label="승인 대기"
                                      variant="warning"
                                    />
                                  </HStack>
                                  <Text type="supporting" color="secondary">
                                    승인 전까지 캘린더와 단톡방 공지는 변경되지
                                    않습니다.
                                  </Text>
                                  <TextInput
                                    label="수정·거절 메모"
                                    width="100%"
                                    value={inlineHitlNote}
                                    placeholder={
                                      isPrivateRoom
                                        ? '원하는 조건을 적어주세요 (예: 조용한 한식당)'
                                        : '예: 시끄러운 이자카야는 싫어요'
                                    }
                                    onChange={setInlineHitlNote}
                                  />
                                  <HStack gap={2} wrap="wrap">
                                    <Button
                                      label={
                                        isPrivateRoom
                                          ? '이대로 확정'
                                          : '승인 반영'
                                      }
                                      variant="primary"
                                      size="sm"
                                      icon={<Icon icon={CheckIcon} size="sm" />}
                                      isLoading={isHitlSubmitting}
                                      onClick={() =>
                                        void handleHitlDecision(
                                          'approve',
                                          inlineHitlNote,
                                        )
                                      }
                                    />
                                    <Button
                                      label={
                                        isPrivateRoom
                                          ? '19:30으로 변경'
                                          : '19:30 수정'
                                      }
                                      variant="secondary"
                                      size="sm"
                                      icon={
                                        <Icon
                                          icon={PencilSquareIcon}
                                          size="sm"
                                        />
                                      }
                                      isLoading={isHitlSubmitting}
                                      onClick={() =>
                                        void handleHitlDecision(
                                          'edit',
                                          inlineHitlNote,
                                        )
                                      }
                                    />
                                    <Button
                                      label={
                                        isPrivateRoom
                                          ? '다른 곳 추천'
                                          : '거절 · 학습'
                                      }
                                      variant="destructive"
                                      size="sm"
                                      icon={
                                        <Icon icon={NoSymbolIcon} size="sm" />
                                      }
                                      isLoading={isHitlSubmitting}
                                      onClick={() =>
                                        void handleHitlDecision(
                                          'reject',
                                          inlineHitlNote,
                                        )
                                      }
                                    />
                                  </HStack>
                                </VStack>
                              </Card>
                            </ChatMessageBubble>
                          )}

                          {!isPrivateRoom && (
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
                                label="에이전트 검증 패널에서 6단 관문과 근거 보기"
                                onClick={() => openInspector('deliverables')}
                                variant="muted"
                                padding={2}
                                maxWidth={480}>
                                <HStack gap={2} vAlign="center" width="100%">
                                  <StackItem>
                                    <Badge
                                      label={runResult.final_status}
                                      variant={statusBadgeVariant(
                                        runResult.final_status,
                                      )}
                                    />
                                  </StackItem>
                                  <StackItem size="fill">
                                    <Text type="supporting" weight="medium">
                                      공지 초안 · 원문 근거 · 6단 관문 상세 보기
                                    </Text>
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
                          )}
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
                    label="에이전트 검증 패널 너비 조절"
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
                    onHitlDecision={(dec, note) =>
                      void handleHitlDecision(dec, note)
                    }
                    onRunAb={() => void handleRunAb()}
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

      <CreateRoomDialog
        isOpen={isCreateRoomOpen}
        isSubmitting={isCreatingRoom}
        defaultOwnerName={authUser?.display_name}
        onOpenChange={setIsCreateRoomOpen}
        onCreate={handleCreateRoom}
      />

      <ProfileSettingsDialog
        isOpen={isProfileDialogOpen}
        authUser={authUser}
        displayNameInput={profileNickname}
        prefsText={prefsText}
        maxTravelMinutes={maxTravelMinutes}
        transportMode={transportMode}
        profileVariant={profileVariant}
        hasProfileB={Boolean(activeScenario?.has_profile_b)}
        fixedScheduleCount={
          activeScenario?.user_profile.fixed_schedules?.length ?? 0
        }
        hasActiveRoom={Boolean(activeScenario)}
        isSaving={isSavingProfile}
        onOpenChange={setIsProfileDialogOpen}
        onDisplayNameChange={setProfileNickname}
        onPrefsTextChange={setPrefsText}
        onMaxTravelChange={setMaxTravelMinutes}
        onTransportModeChange={setTransportMode}
        onProfileVariantChange={handleProfileVariantChange}
        onOpenFixedSchedule={() => setIsFixedScheduleOpen(true)}
        onSave={handleSaveProfile}
      />

      <FixedScheduleDialog
        isOpen={isFixedScheduleOpen}
        schedules={activeScenario?.user_profile.fixed_schedules ?? []}
        isSubmitting={isUpdatingSchedule}
        onOpenChange={setIsFixedScheduleOpen}
        onAdd={handleAddFixedSchedule}
        onDelete={handleDeleteFixedSchedule}
      />

      <AuthDialog
        isOpen={isAuthOpen}
        subtitle={authSubtitle}
        googleEnabled={googleOAuthEnabled}
        kakaoEnabled={kakaoOAuthEnabled}
        pendingInviteToken={pendingInviteToken}
        onOpenChange={setIsAuthOpen}
        onAuthenticated={handleAuthenticated}
      />

      <Dialog
        isOpen={isArtifactDialogOpen}
        onOpenChange={setIsArtifactDialogOpen}
        purpose="info"
        variant="fullscreen">
        <Layout
          header={
            <DialogHeader
              title="에이전트 검증 패널"
              subtitle={activeScenario?.room_name ?? '결과물 · HITL'}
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
                onHitlDecision={(dec, note) =>
                  void handleHitlDecision(dec, note)
                }
                onRunAb={() => void handleRunAb()}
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
