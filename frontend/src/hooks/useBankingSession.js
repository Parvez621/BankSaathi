import { useEffect, useRef, useState } from 'react';
import { assistantReply } from '../i18n';
import { api, ApiError, errorKey } from '../services/api';
import { conversationValue } from '../services/details';

export function useBankingSession() {
  const [session, setSession] = useState(null);
  const [conversation, setConversation] = useState([]);
  const [pending, setPending] = useState(null);
  const [error, setError] = useState(null);
  const auth = useRef(null);
  const active = useRef(null);
  const current = useRef(null);

  function reset() {
    active.current?.abort();
    active.current = null;
    auth.current = null;
    current.current = null;
    setSession(null);
    setConversation([]);
    setPending(null);
    setError(null);
  }

  useEffect(() => () => active.current?.abort(), []);

  function apply(result, { message, replace = false, spoken = false } = {}) {
    const { session_token: token, ...snapshot } = result;
    if (token) auth.current = { id: snapshot.session_id, token };
    const prior = current.current;
    const updates = [
      ...(message ? [{ role: 'user', text: conversationValue(message, prior), spoken }] : []),
      { role: 'assistant', ...assistantReply(snapshot.assistant_message, snapshot.language) },
    ];
    current.current = snapshot;
    setSession(snapshot);
    setConversation((previous) => [...(replace ? [] : previous.slice(-28)), ...updates]);
    return snapshot;
  }

  async function run(kind, operation) {
    if (active.current) return null;
    const controller = new AbortController();
    active.current = controller;
    setError(null);
    setPending(kind);
    try {
      return await operation(controller.signal);
    } catch (failure) {
      if (failure.code === 'review_changed' && !controller.signal.aborted) {
        try {
          const latest = await api.get(auth.current, controller.signal);
          if (!controller.signal.aborted) {
            apply(latest);
            setError('reviewChanged');
          }
          return null;
        } catch (refreshFailure) {
          failure = refreshFailure;
        }
      }
      if (controller.signal.aborted) return null;
      if (kind !== 'create' && (failure.status === 401 || failure.status === 404)) {
        reset();
      }
      setError(errorKey(failure));
      return null;
    } finally {
      if (active.current === controller) {
        active.current = null;
        setPending(null);
      }
    }
  }

  const create = (language, workflowId, message, spoken) => run('create', async (signal) => {
    let workflow = workflowId;
    if (message) {
      const intent = await api.intent({ language, message }, signal);
      if (!intent.workflow_id || intent.requires_clarification) {
        setError('noWorkflow');
        return null;
      }
      workflow = intent.workflow_id;
    }
    const result = await api.create({ language, workflow_id: workflow, ...(message ? { message } : {}) }, signal);
    if (signal.aborted) return null;
    return apply(result, { message, replace: true, spoken });
  });

  const resume = () => run('resume', async (signal) => {
    const result = await api.get(auth.current, signal);
    if (signal.aborted) return null;
    if (result.review_revision !== current.current?.review_revision || result.assistant_message !== current.current?.assistant_message || result.state !== current.current?.state) {
      return apply(result);
    }
    return result;
  });

  const message = (input, spoken) => run('message', async (signal) => {
    const result = await api.message(auth.current, input, session.review_revision, signal);
    return signal.aborted ? null : apply(result, { message: input, spoken });
  });

  const action = (input) => run('action', async (signal) => {
    const result = await api.action(auth.current,
      input.action === 'CONFIRM' ? { ...input, review_revision: session.review_revision } : input, signal);
    return signal.aborted ? null : apply(result);
  });

  return {
    session, conversation, pending, error, create, resume, message, action, reset,
    clearError: () => setError(null),
    review: () => run('review', async (signal) => {
      const result = await api.review(auth.current, signal);
      if (signal.aborted) return null;
      if (result.review_revision !== session.review_revision) throw new ApiError(409, 'review_changed');
      return result;
    }),
    pdf: () => run('pdf', (signal) => api.pdf(auth.current, signal)),
    credentials: () => auth.current,
  };
}
