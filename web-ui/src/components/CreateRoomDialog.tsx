import {useState} from 'react';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {VStack, HStack, StackItem} from '@astryxdesign/core/Layout';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Button} from '@astryxdesign/core/Button';
import type {CreateRoomParams} from '../api';

interface CreateRoomDialogProps {
  isOpen: boolean;
  isSubmitting: boolean;
  defaultOwnerName?: string;
  onOpenChange: (open: boolean) => void;
  onCreate: (params: CreateRoomParams) => Promise<void>;
}

function getTodayDateString(): string {
  return new Date().toISOString().slice(0, 10);
}

export function CreateRoomDialog({
  isOpen,
  isSubmitting,
  defaultOwnerName,
  onOpenChange,
  onCreate,
}: CreateRoomDialogProps) {
  const [roomName, setRoomName] = useState('');
  const [meetingTitle, setMeetingTitle] = useState('');
  const [meetingDate, setMeetingDate] = useState(getTodayDateString);
  const [startTime, setStartTime] = useState('18:00');
  const [endTime, setEndTime] = useState('20:00');
  const [location, setLocation] = useState('강남역');

  const handleSubmit = async () => {
    const cleanRoomName = roomName.trim() || '새 모임방';
    await onCreate({
      room_name: cleanRoomName,
      participants: defaultOwnerName?.trim() ? [defaultOwnerName.trim()] : [],
      meeting_title: meetingTitle.trim() || `${cleanRoomName} 모임`,
      meeting_date: meetingDate.trim() || getTodayDateString(),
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
          subtitle="비공개 모임방을 만들고 초대 링크를 친구에게 보내면 바로 함께 대화할 수 있어요."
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
            label="약속 제목 (선택)"
            width="100%"
            value={meetingTitle}
            placeholder="비워두면 모임방 이름 사용"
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
                placeholder="예: 성수역"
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
