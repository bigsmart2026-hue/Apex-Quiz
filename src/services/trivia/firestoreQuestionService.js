/**
 * Firestore question bank service.
 * No-op when Firebase is not configured — the question engine
 * falls back to external APIs and the local question bank.
 */
import {
  collection, query, where, limit as firestoreLimit, getDocs,
} from 'firebase/firestore';
import { db } from '../firebase.config';
import { normalizeFirestoreQuestion } from '../../utils/normalizeQuestion';
import { QUESTIONS_COLLECTION } from '../../utils/constants';

export async function fetchFirestoreQuestions({ categoryId, difficulty, amount }) {
  void categoryId;
  void difficulty;
  void amount;
  if (!db) return [];
  const constraints = [
    where('categoryId', '==', categoryId),
    where('active', '==', true),
  ];
  if (difficulty) constraints.push(where('difficulty', '==', difficulty));
  constraints.push(firestoreLimit(amount));

  const q = query(collection(db, QUESTIONS_COLLECTION), ...constraints);
  const snap = await getDocs(q);
  return snap.docs.map(normalizeFirestoreQuestion);
}

export async function isDuplicateQuestion(categoryId, hash) {
  void categoryId;
  void hash;
  if (!db) return false;
  const q = query(
    collection(db, QUESTIONS_COLLECTION),
    where('categoryId', '==', categoryId),
    where('questionHash', '==', hash),
  );
  const snap = await getDocs(q);
  return !snap.empty;
}
