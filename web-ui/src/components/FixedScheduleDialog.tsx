import {useState} from 'react';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {VStack, HStack, StackItem} from '@astryxdesign/core/Layout';
import {List, ListItem} from '@astryxdesign/core/List';
import {Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Button} from '@astryxdesign/core/Button';
import {Divider} from '@astryxdesign/core/Divider';
import {Icon} from '@astryxdesign/core/Icon';
import {TrashIcon, PlusIcon} from '@heroicons/react/24/outline';
import type {FixedSchedule} from '../types';

interface FixedScheduleDialogProps {
  isOpen: boolean;
  schedules: FixedSchedule[];
  isSubmitting: boolean;
  onOpenChange: (open: boolean) => void;
  onAdd: (item: {
    title: string;
    date: string;
    start_time: string;
    end_time: string;
    location: string;
  }) => Promise<void>;
  onDelete: (eventId: string) => Promise<void>;
}

export function FixedScheduleDialog({
  isOpen,
  schedules,
  isSubmitting,
  onOpenChange,
  onAdd,
  onDelete,
}: FixedScheduleDialogProps) {
  const [title, setTitle] = useState('정보처리기사 특강');
  const [date, setDate] = useState('2026-12-12');
  const [startTime, setStartTime] = useState('15:00');
  const [endTime, setEndTime] = useState('17:30');
  const [location, setLocation] = useState('신촌');

  const handleAdd = async () => {
    if (!title.trim() || !date.trim()) return;
    await onAdd({
      title: title.trim(),
      date: date.trim(),
      start_time: startTime.trim() || '15:00',
      end_time: endTime.trim() || '17:30',
      location: location.trim() || '서울',
    });
  };

  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      purpose="form"
      width={480}
      padding={4}>
      <VStack gap={4}>
        <DialogHeader
          title="내 고정 일정 관리"
          subtitle="모이미가 +30분 이동 버퍼를 계산해 일정 충돌을 자동 감지합니다."
          onOpenChange={onOpenChange}
        />

        {schedules.length === 0 ? (
          <Text type="supporting" color="secondary">
            등록된 고정 일정이 없습니다. 아래에서 시험·회의 등 일정을 추가해
            보세요.
          </Text>
        ) : (
          <List density="compact" hasDividers edge="flush">
            {schedules.map(fs => (
              <ListItem
                key={fs.event_id}
                itemKey={fs.event_id}
                label={fs.title}
                description={`${fs.date} ${fs.start_time}~${fs.end_time} · ${fs.location}`}
                endContent={
                  <Button
                    label="고정 일정 삭제"
                    variant="ghost"
                    size="sm"
                    isIconOnly
                    icon={<Icon icon={TrashIcon} size="sm" />}
                    isDisabled={isSubmitting}
                    onClick={() => void onDelete(fs.event_id)}
                  />
                }
              />
            ))}
          </List>
        )}

        <Divider />

        <VStack gap={3}>
          <Text type="label" weight="semibold">
            새 고정 일정 추가
          </Text>
          <TextInput
            label="일정 이름"
            width="100%"
            value={title}
            onChange={setTitle}
          />
          <HStack gap={2} width="100%">
            <StackItem size="fill">
              <TextInput
                label="날짜 (YYYY-MM-DD)"
                width="100%"
                value={date}
                onChange={setDate}
              />
            </StackItem>
            <StackItem size="fill">
              <TextInput
                label="장소"
                width="100%"
                value={location}
                onChange={setLocation}
              />
            </StackItem>
          </HStack>
          <HStack gap={2} width="100%">
            <StackItem size="fill">
              <TextInput
                label="시작 시각"
                width="100%"
                value={startTime}
                onChange={setStartTime}
              />
            </StackItem>
            <StackItem size="fill">
              <TextInput
                label="종료 시각"
                width="100%"
                value={endTime}
                onChange={setEndTime}
              />
            </StackItem>
          </HStack>
          <HStack gap={2} hAlign="end">
            <Button
              label="닫기"
              variant="ghost"
              onClick={() => onOpenChange(false)}
            />
            <Button
              label="고정 일정 추가"
              variant="primary"
              icon={<Icon icon={PlusIcon} size="sm" />}
              isLoading={isSubmitting}
              onClick={() => void handleAdd()}
            />
          </HStack>
        </VStack>
      </VStack>
    </Dialog>
  );
}
