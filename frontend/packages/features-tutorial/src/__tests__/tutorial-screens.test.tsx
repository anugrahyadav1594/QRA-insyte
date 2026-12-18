import '@testing-library/jest-dom/vitest';
import React from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import {
  createInsyteQueryClient,
  PROGRESSION_STATES,
  type InsyteApiAdapter,
  type ProgressionSnapshot,
} from '@insyte/api-client';
import { LEVEL_1_STAGES } from '../constants';
import { Level1EntryScreen } from '../Level1EntryScreen';
import { TutorialCompleteScreen } from '../TutorialCompleteScreen';
import { TutorialShell } from '../TutorialShell';

function createStubAdapter(override?: Partial<InsyteApiAdapter>): InsyteApiAdapter {
  const progression: ProgressionSnapshot = {
    state: 'not_started',
    assessmentEligible: false,
    currentStage: 1,
    completedStagesCount: 0,
    totalStages: 6,
    xpBalance: '0',
    bestScore: null,
    graduated: false,
  };

  return {
    isProvisionalMock: false,
    getAuthMe: async () => ({ id: '00000000-0000-4000-8000-000000000001' }),
    getProgression: async () => progression,
    startTutorial: async () => progression,
    startOrResumeReplay: async () => ({
      sessionId: '00000000-0000-4000-8000-000000000001',
      status: 'active',
      stageNumber: 1,
      checkpointIndex: 0,
      visibleCandles: [],
      promptId: 'stage-1-checkpoint-0',
      explanation: null,
      prompt: null,
      answerFields: [],
      position: '0'.repeat(64),
      allowedActions: ['submit'],
      submitted: false,
      feedbackCode: null,
      feedbackMessage: null,
      completed: false,
    }),
    getTutorialState: async () => ({
      sessionId: '00000000-0000-4000-8000-000000000001',
      status: 'active',
      stageNumber: 1,
      checkpointIndex: 0,
      visibleCandles: [],
      promptId: 'stage-1-checkpoint-0',
      explanation: null,
      prompt: null,
      answerFields: [],
      position: '0'.repeat(64),
      allowedActions: ['submit'],
      submitted: false,
      feedbackCode: null,
      feedbackMessage: null,
      completed: false,
    }),
    submitReplayCheckpoint: vi.fn(),
    advanceReplay: vi.fn(),
    getAssessmentEntry: async () => ({
      ...progression,
      activeAttemptId: null,
      lastCompletedAttemptId: null,
      retryFromAttemptId: null,
      contentInstalled: true,
    }),
    startOrResumeAssessment: vi.fn(),
    getCurrentAssessment: vi.fn(),
    getAssessmentAttempt: vi.fn(),
    submitAssessmentQuestion: vi.fn(),
    requestAssessmentHint: vi.fn(),
    advanceAssessment: vi.fn(),
    evaluateAssessment: vi.fn(),
    getAssessmentResult: vi.fn(),
    getProfile: vi.fn(),
    getCodex: vi.fn(),
    ...override,
  };
}

function renderWithQuery(ui: React.ReactElement) {
  const client = createInsyteQueryClient();
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

describe('Level1EntryScreen', () => {
  it('renders objective, 20-30 minute estimate, and all six stage titles', async () => {
    const adapter = createStubAdapter();
    renderWithQuery(
      <Level1EntryScreen
        adapter={adapter}
        onStartOrResumeTutorial={vi.fn()}
        onOpenTutorialComplete={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText('Level 1 — Chart Foundations')).toBeInTheDocument();
    });
    expect(screen.getByText(/20–30 minutes/i)).toBeInTheDocument();
    expect(screen.getByText(/\[PLACEHOLDER-COPY: level 1 objective\]/)).toBeInTheDocument();
    for (const stage of LEVEL_1_STAGES) {
      expect(screen.getByText(stage.title)).toBeInTheDocument();
    }
  });

  it.each(PROGRESSION_STATES)('renders progression state "%s"', async (state) => {
    const snapshot: ProgressionSnapshot = {
      state,
      assessmentEligible: state === 'assessment_available' || state === 'graduated',
      currentStage: 2,
      completedStagesCount: state === 'not_started' ? 0 : 6,
      totalStages: 6,
      xpBalance: '0',
      bestScore: null,
      graduated: state === 'graduated',
    };
    const adapter = createStubAdapter({
      getProgression: async () => snapshot,
    });

    renderWithQuery(
      <Level1EntryScreen
        adapter={adapter}
        onStartOrResumeTutorial={vi.fn()}
        onOpenTutorialComplete={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/Current progression state:/i)).toBeInTheDocument();
    });
  });

  it('renders UnavailableState for unknown progression state', async () => {
    const adapter = createStubAdapter({
      getProgression: async () => ({
        state: 'unknown_backend_state',
        assessmentEligible: true,
        currentStage: null,
        completedStagesCount: 0,
        totalStages: 6,
        xpBalance: '0',
        bestScore: null,
        graduated: false,
      }),
    });

    renderWithQuery(
      <Level1EntryScreen
        adapter={adapter}
        onStartOrResumeTutorial={vi.fn()}
        onOpenTutorialComplete={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/State unavailable/i);
    });
  });
});

describe('TutorialCompleteScreen (direct URL state matrix)', () => {
  it.each(PROGRESSION_STATES)(
    'renders state "%s" and only unlocks assessment when canEnterAssessment is true',
    async (state) => {
      const lockedAdapter = createStubAdapter({
        getProgression: async () => ({
          state,
          assessmentEligible: false,
          currentStage: 6,
          completedStagesCount: 6,
          totalStages: 6,
          xpBalance: '0',
          bestScore: null,
          graduated: false,
        }),
      });

      const { unmount } = renderWithQuery(
        <TutorialCompleteScreen adapter={lockedAdapter} onBackToEntry={vi.fn()} />,
      );

      await waitFor(() => {
        expect(screen.getByText(/Assessment remains locked/i)).toBeInTheDocument();
      });
      expect(screen.queryByText(/Assessment is unlocked/i)).not.toBeInTheDocument();
      unmount();

      if (state === 'assessment_available' || state === 'graduated') {
        const unlockedAdapter = createStubAdapter({
          getProgression: async () => ({
            state,
            assessmentEligible: true,
            currentStage: 6,
            completedStagesCount: 6,
            totalStages: 6,
            xpBalance: '100',
            bestScore: '84',
            graduated: state === 'graduated',
          }),
        });

        renderWithQuery(
          <TutorialCompleteScreen
            adapter={unlockedAdapter}
            onBackToEntry={vi.fn()}
            onEnterAssessment={vi.fn()}
          />,
        );

        await waitFor(() => {
          expect(screen.getByText(/Assessment is unlocked/i)).toBeInTheDocument();
        });
      }
    },
  );

  it('renders UnavailableState for unknown progression state on /tutorial/complete', async () => {
    const adapter = createStubAdapter({
      getProgression: async () => ({
        state: 'unknown_complete_state',
        assessmentEligible: true,
        currentStage: null,
        completedStagesCount: 6,
        totalStages: 6,
        xpBalance: '0',
        bestScore: null,
        graduated: false,
      }),
    });

    renderWithQuery(<TutorialCompleteScreen adapter={adapter} onBackToEntry={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/State unavailable/i);
    });
    expect(screen.queryByText(/Assessment is unlocked/i)).not.toBeInTheDocument();
  });
});

describe('TutorialShell (direct URL state matrix & orientation)', () => {
  it.each(PROGRESSION_STATES)('renders TutorialShell for progression state "%s"', async (state) => {
    const adapter = createStubAdapter({
      getProgression: async () => ({
        state,
        assessmentEligible: state === 'assessment_available',
        currentStage: 1,
        completedStagesCount: 0,
        totalStages: 6,
        xpBalance: '0',
        bestScore: null,
        graduated: false,
      }),
    });

    renderWithQuery(
      <TutorialShell adapter={adapter} onBackToEntry={vi.fn()} onOpenComplete={vi.fn()} />,
    );

    expect(await screen.findByTestId('chart-slot')).toBeInTheDocument();
  });

  it('renders UnavailableState for unknown progression state on /tutorial', async () => {
    const adapter = createStubAdapter({
      getProgression: async () => ({
        state: 'unknown_tutorial_state',
        assessmentEligible: true,
        currentStage: null,
        completedStagesCount: 0,
        totalStages: 6,
        xpBalance: '0',
        bestScore: null,
        graduated: false,
      }),
    });

    renderWithQuery(
      <TutorialShell adapter={adapter} onBackToEntry={vi.fn()} onOpenComplete={vi.fn()} />,
    );

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/State unavailable/i);
    });
  });
  it('does not unmount chart-slot or lose in-memory draft state across orientation changes', async () => {
    const user = userEvent.setup();
    const adapter = createStubAdapter();

    renderWithQuery(
      <TutorialShell
        adapter={adapter}
        onBackToEntry={vi.fn()}
        onOpenComplete={vi.fn()}
      />,
    );

    const chartSlotBefore = await screen.findByTestId('chart-slot');
    const draftInput = screen.getByLabelText(/Unsubmitted Draft Scratchpad/i);
    await user.type(draftInput, 'my orientation draft');
    expect(draftInput).toHaveValue('my orientation draft');

    // Simulate mobile portrait -> landscape -> desktop resize & orientationchange
    act(() => {
      Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 844 });
      Object.defineProperty(window, 'innerHeight', { writable: true, configurable: true, value: 390 });
      window.dispatchEvent(new Event('orientationchange'));
      window.dispatchEvent(new Event('resize'));
    });

    act(() => {
      Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 1280 });
      Object.defineProperty(window, 'innerHeight', { writable: true, configurable: true, value: 800 });
      window.dispatchEvent(new Event('resize'));
    });

    const chartSlotAfter = screen.getByTestId('chart-slot');
    expect(chartSlotAfter).toBe(chartSlotBefore);
    expect(screen.getByLabelText(/Unsubmitted Draft Scratchpad/i)).toHaveValue(
      'my orientation draft',
    );
  });
});
