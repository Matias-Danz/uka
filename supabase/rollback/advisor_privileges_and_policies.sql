-- Use only as a full transaction to restore the previous grants and policies.
BEGIN;
SET LOCAL lock_timeout='3s';
SET LOCAL statement_timeout='25s';
SET LOCAL search_path = public, pg_temp;
GRANT EXECUTE ON FUNCTION public.handle_new_uka_user() TO PUBLIC, anon, authenticated;
DROP FUNCTION public.uka_accept_friend_request(uuid);
ALTER FUNCTION uka_private.uka_accept_friend_request(uuid) SET SCHEMA public;
GRANT EXECUTE ON FUNCTION public.uka_accept_friend_request(uuid) TO anon;
DROP FUNCTION public.uka_decline_friend_request(uuid);
ALTER FUNCTION uka_private.uka_decline_friend_request(uuid) SET SCHEMA public;
GRANT EXECUTE ON FUNCTION public.uka_decline_friend_request(uuid) TO anon;
GRANT EXECUTE ON FUNCTION public.uka_follow_new_friendship() TO PUBLIC, anon, authenticated;
DROP FUNCTION public.uka_get_profile_saved_events(uuid);
ALTER FUNCTION uka_private.uka_get_profile_saved_events(uuid) SET SCHEMA public;
GRANT EXECUTE ON FUNCTION public.uka_get_profile_saved_events(uuid) TO anon;
ALTER FUNCTION public.uka_is_moderator() SECURITY DEFINER;
GRANT EXECUTE ON FUNCTION public.uka_is_moderator() TO anon;
DROP FUNCTION public.uka_mark_conversation_seen(uuid);
ALTER FUNCTION uka_private.uka_mark_conversation_seen(uuid) SET SCHEMA public;
GRANT EXECUTE ON FUNCTION public.uka_mark_conversation_seen(uuid) TO anon;
DROP FUNCTION public.uka_react_to_message(uuid,text);
ALTER FUNCTION uka_private.uka_react_to_message(uuid,text) SET SCHEMA public;
GRANT EXECUTE ON FUNCTION public.uka_react_to_message(uuid,text) TO anon;
DROP FUNCTION public.uka_review_submission(uuid,boolean);
ALTER FUNCTION uka_private.uka_review_submission(uuid,boolean) SET SCHEMA public;
DROP FUNCTION public.uka_send_direct_message(uuid,text,text);
ALTER FUNCTION uka_private.uka_send_direct_message(uuid,text,text) SET SCHEMA public;
GRANT EXECUTE ON FUNCTION public.uka_send_direct_message(uuid,text,text) TO anon;
DROP FUNCTION public.uka_send_friend_request(uuid);
ALTER FUNCTION uka_private.uka_send_friend_request(uuid) SET SCHEMA public;
GRANT EXECUTE ON FUNCTION public.uka_send_friend_request(uuid) TO anon;
CREATE OR REPLACE VIEW public.public_approved_submissions AS  SELECT id,
    title,
    artist,
    category,
    venue,
    city,
    event_date,
    event_time,
    price,
    ticket_url,
    description,
    lat,
    lng
   FROM event_submissions
  WHERE (status = 'approved'::text);
ALTER VIEW public.public_approved_submissions RESET (security_invoker);
GRANT ALL ON public.public_approved_submissions TO anon, authenticated;
DROP FUNCTION uka_private.approved_events();
DROP SCHEMA uka_private;
ALTER POLICY chat_preferences_delete_own ON public.chat_preferences USING ((user_id = auth.uid()));
ALTER POLICY chat_preferences_insert_own ON public.chat_preferences WITH CHECK ((user_id = auth.uid()));
ALTER POLICY chat_preferences_read_own ON public.chat_preferences USING ((user_id = auth.uid()));
ALTER POLICY chat_preferences_update_own ON public.chat_preferences USING ((user_id = auth.uid())) WITH CHECK ((user_id = auth.uid()));
ALTER POLICY direct_message_reactions_read_participants ON public.direct_message_reactions USING ((EXISTS ( SELECT 1
   FROM direct_messages m
  WHERE ((m.id = direct_message_reactions.message_id) AND ((m.sender_id = auth.uid()) OR (m.recipient_id = auth.uid()))))));
ALTER POLICY direct_messages_read_participants ON public.direct_messages USING (((auth.uid() = sender_id) OR (auth.uid() = recipient_id)));
ALTER POLICY event_comments_delete ON public.event_comments USING ((user_id = auth.uid()));
ALTER POLICY event_comments_insert ON public.event_comments WITH CHECK ((user_id = auth.uid()));
ALTER POLICY event_comments_update ON public.event_comments USING ((user_id = auth.uid())) WITH CHECK ((user_id = auth.uid()));
ALTER POLICY event_likes_delete ON public.event_likes USING ((user_id = auth.uid()));
ALTER POLICY event_likes_insert ON public.event_likes WITH CHECK ((user_id = auth.uid()));
ALTER POLICY event_shares_insert ON public.event_shares WITH CHECK (((sender_id = auth.uid()) AND (EXISTS ( SELECT 1
   FROM friendships f
  WHERE (((f.user_a = auth.uid()) AND (f.user_b = event_shares.recipient_id)) OR ((f.user_b = auth.uid()) AND (f.user_a = event_shares.recipient_id)))))));
ALTER POLICY event_shares_read ON public.event_shares USING (((sender_id = auth.uid()) OR (recipient_id = auth.uid())));
ALTER POLICY event_shares_update ON public.event_shares USING ((recipient_id = auth.uid())) WITH CHECK ((recipient_id = auth.uid()));
ALTER POLICY friend_requests_delete ON public.friend_requests USING (((sender_id = auth.uid()) OR (receiver_id = auth.uid())));
ALTER POLICY friend_requests_read ON public.friend_requests USING (((sender_id = auth.uid()) OR (receiver_id = auth.uid())));
ALTER POLICY friendships_delete ON public.friendships USING (((user_a = auth.uid()) OR (user_b = auth.uid())));
ALTER POLICY friendships_read ON public.friendships USING (((user_a = auth.uid()) OR (user_b = auth.uid())));
ALTER POLICY profile_follows_delete_own ON public.profile_follows USING ((follower_id = auth.uid()));
ALTER POLICY profile_follows_insert_own ON public.profile_follows WITH CHECK ((follower_id = auth.uid()));
ALTER POLICY profiles_insert_own ON public.profiles WITH CHECK ((id = auth.uid()));
ALTER POLICY profiles_update_own ON public.profiles USING ((id = auth.uid())) WITH CHECK ((id = auth.uid()));
DROP POLICY admin_edits_write_insert ON public.uka_admin_event_edits;
DROP POLICY admin_edits_write_update ON public.uka_admin_event_edits;
DROP POLICY admin_edits_write_delete ON public.uka_admin_event_edits;
CREATE POLICY admin_edits_write ON public.uka_admin_event_edits FOR ALL TO authenticated USING ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid)))));
DROP POLICY admin_events_write_insert ON public.uka_admin_events;
DROP POLICY admin_events_write_update ON public.uka_admin_events;
DROP POLICY admin_events_write_delete ON public.uka_admin_events;
CREATE POLICY admin_events_write ON public.uka_admin_events FOR ALL TO authenticated USING ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid)))));
ALTER POLICY favorites_delete_own ON public.user_favorites USING ((user_id = auth.uid()));
ALTER POLICY favorites_insert_own ON public.user_favorites WITH CHECK ((user_id = auth.uid()));
ALTER POLICY favorites_read_own ON public.user_favorites USING ((user_id = auth.uid()));
ALTER POLICY favorites_update_own ON public.user_favorites USING ((user_id = auth.uid())) WITH CHECK ((user_id = auth.uid()));
DROP INDEX public.chat_preferences_friend_id_fk_idx;
DROP INDEX public.direct_message_reactions_user_id_fk_idx;
DROP INDEX public.event_comments_user_id_fk_idx;
DROP INDEX public.event_shares_sender_id_fk_idx;
DROP INDEX public.event_submissions_submitted_by_fk_idx;
DROP INDEX public.event_submissions_reviewed_by_fk_idx;
NOTIFY pgrst,'reload schema';
COMMIT;
