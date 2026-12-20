import { useState, type FormEvent } from "react";
import { Star } from "lucide-react";
import { Modal } from "../../components/Modal";
import { copy } from "./copy";
import { ApiError, screening, type Language } from "../../api/screening";

interface Props {
  token: string;
  language: Language;
  onClose: () => void;
  onSuccess: () => void;
  onExpired: () => void;
}

export function Feedback({
  language,
  token,
  onClose,
  onSuccess,
  onExpired,
}: Props) {
  const t = copy[language];
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function send(event: FormEvent) {
    event.preventDefault();
    if (!rating || pending) return;
    setPending(true);
    setFailed(false);
    try {
      await screening.giveFeedback(token, rating, comment.trim());
      onSuccess();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return onExpired();
      setFailed(true);
      setPending(false);
    }
  }

  return (
    <Modal title={t.experience} closeLabel={t.close} onClose={onClose}>
      <form onSubmit={send}>
        <fieldset className="stars">
          <legend className="sr-only">{t.rating}</legend>
          {[1, 2, 3, 4, 5].map((score) => (
            <label key={score}>
              <input
                className="star-control"
                type="radio"
                name="rating"
                aria-label={t.stars(score)}
                checked={rating === score}
                onChange={() => setRating(score)}
              />
              <Star
                size={29}
                fill={score <= rating ? "currentColor" : "none"}
              />
            </label>
          ))}
        </fieldset>
        <label className="block font-medium">
          {t.comment}
          <textarea
            className="comment"
            rows={3}
            maxLength={500}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder={t.caution}
          />
        </label>
        {failed && (
          <p role="alert" className="error">
            {t.feedbackFailed}
          </p>
        )}
        <button
          className="primary w-full"
          type="submit"
          disabled={!rating || pending}
        >
          {pending ? t.sending : t.submit}
        </button>
      </form>
    </Modal>
  );
}
