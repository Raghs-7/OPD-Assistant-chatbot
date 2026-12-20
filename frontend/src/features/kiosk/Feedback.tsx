import { useState, type FormEvent } from "react";
import { Star } from "lucide-react";
import { Modal } from "../../components/Modal";
import { ApiError, screening } from "../../api/screening";

interface Props {
  token: string;
  onClose: () => void;
  onSuccess: () => void;
  onExpired: () => void;
}

export function Feedback({ token, onClose, onSuccess, onExpired }: Props) {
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
    <Modal title="How was your experience?" onClose={onClose}>
      <form onSubmit={send}>
        <fieldset className="stars">
          <legend className="sr-only">Star rating</legend>
          {[1, 2, 3, 4, 5].map((score) => (
            <label key={score}>
              <input
                className="star-control"
                type="radio"
                name="rating"
                aria-label={score === 1 ? "1 star" : `${score} stars`}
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
          Comments (optional)
          <textarea
            className="comment"
            rows={3}
            maxLength={500}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Leave out personal and medical details."
          />
        </label>
        {failed && (
          <p role="alert" className="error">
            Couldn’t submit feedback. Please try again.
          </p>
        )}
        <button
          className="primary w-full"
          type="submit"
          disabled={!rating || pending}
        >
          {pending ? "Sending…" : "Submit feedback"}
        </button>
      </form>
    </Modal>
  );
}
