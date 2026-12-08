import {useState} from 'react';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {VStack, HStack, StackItem} from '@astryxdesign/core/Layout';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Button} from '@astryxdesign/core/Button';
import type {CreateRoomParams} from '../api';

interface CreateRoomDialogProps {
  isOpen: boolean;
  isSubmitting: boolean;
  onOpenChange: (open: boolean) => void;
  onCreate: (params: CreateRoomParams) => Promise<void>;
}

export function CreateRoomDialog({
  isOpen,
  isSubmitting,
  onOpenChange,
  onCreate,
}: CreateRoomDialogProps) {
  const [roomName, setRoomName] = useState('');
  const [participantsText, setParticipantsText] = useState('김정현, 이승현');
  const [meetingTitle, setMeetingTitle] = useState('');
  const [meetingDate, setMeetingDate] = useState('2026-12-12');
  const [startTime, setStartTime] = useState('18:00');
  const [endTime, setEndTime] = useState('20:00');
  const [location, setLocation] = useState('강남역');

  const handleSubmit = async () => {
    const cleanRoomName = roomName.trim() || '새 모임방';
    const participants = participantsText
      .split(',')
      .map(s => s.trim())
      .filter(Boolean);
    await onCreate({
      room_name: cleanRoomName,
      participants: participants.length > 0 ? participants : ['김정현', '친구'],
      meeting_title: meetingTitle.trim() || `${cleanRoomName} 모임`,
      meeting_date: meetingDate.trim() || '2026-12-12',
      start_time: startTime.trim() || '18:00',
      end_time: endTime.trim() || '20:00',
      location: location.trim() || '강남역',
    });
    setRoomName('');
    setMeetingTitle('');
  };

  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      purpose="form"
      width={460}
      padding={4}>
      <VStack gap={4}>
        <DialogHeader
          title="새 모임방 만들기"
          subtitle="약속 일정과 참여자를 입력하면 모이미가 자동 관리합니다."
          onOpenChange={onOpenChange}
        />

        <VStack gap={3}>
          <TextInput
            label="모임방 이름"
            width="100%"
            value={roomName}
            placeholder="예: 성수 주말 브런치 방"
            onChange={setRoomName}
          />
          <TextInput
            label="참여자 (쉼표 구분, 첫 번째가 본인)"
            width="100%"
            value={participantsText}
            placeholder="예: 김정현, 박서준, 이서연"
            onChange={setParticipantsText}
          />
          <TextInput
            label="약속 제목"
            width="100%"
            value={meetingTitle}
            placeholder="예: 성수 브런치 모임"
            onChange={setMeetingTitle}
          />
          <HStack gap={2} width="100%">
            <StackItem size="fill">
              <TextInput
                label="날짜 (YYYY-MM-DD)"
                width="100%"
                value={meetingDate}
                onChange={setMeetingDate}
              />
            </StackItem>
            <StackItem size="fill">
              <TextInput
                label="장소 / 지역"
                width="100%"
                value={location}
                onChange={setLocation}
              />
            </StackItem>
          </HStack>
          <HStack gap={2} width="100%">
            <StackItem size="fill">
              <TextInput
                label="시작 시각 (HH:MM)"
                width="100%"
                value={startTime}
                onChange={setStartTime}
              />
            </StackItem>
            <StackItem size="fill">
              <TextInput
                label="종료 시각 (HH:MM)"
                width="100%"
                value={endTime}
                onChange={setEndTime}
              />
            </StackItem>
          </HStack>
        </VStack>

        <HStack gap={2} hAlign="end">
          <Button
            label="취소"
            variant="ghost"
            isDisabled={isSubmitting}
            onClick={() => onOpenChange(false)}
          />
          <Button
            label="모임방 생성"
            variant="primary"
            isLoading={isSubmitting}
            onClick={() => void handleSubmit()}
          />
        </HStack>
      </VStack>
    </Dialog>
  );
}
