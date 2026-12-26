SET LOCAL lock_timeout='3s';
SET LOCAL statement_timeout='25s';
SET LOCAL search_path = public, pg_temp;

-- Only approved event fields cross the publication boundary. No access to
-- underlying moderation data is granted by this change.
CREATE SCHEMA uka_private;
REVOKE ALL ON SCHEMA uka_private FROM PUBLIC;
GRANT USAGE ON SCHEMA uka_private TO anon, authenticated, service_role;
CREATE FUNCTION uka_private.approved_events()
RETURNS TABLE (id uuid, title text, artist text, category text, venue text, city text, event_date date, event_time time without time zone, price numeric(10,2), ticket_url text, description text, lat double precision, lng double precision)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$ SELECT id,title,artist,category,venue,city,event_date,event_time,price,ticket_url,description,lat,lng
      FROM public.event_submissions WHERE status = 'approved' $$;
REVOKE ALL ON FUNCTION uka_private.approved_events() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION uka_private.approved_events() TO anon, authenticated, service_role;
CREATE OR REPLACE VIEW public.public_approved_submissions WITH (security_invoker = true) AS
 SELECT id,title,artist,category,venue,city,event_date,event_time,price::numeric(10,2) AS price,ticket_url,description,lat,lng
 FROM uka_private.approved_events();
REVOKE ALL ON public.public_approved_submissions FROM anon, authenticated;
GRANT SELECT ON public.public_approved_submissions TO anon, authenticated;

-- Keep RPC names, named parameters and defaults stable for deployed clients.
-- Keep uka_private out of the list of schemas exposed via the Data API.
REVOKE EXECUTE ON FUNCTION public.handle_new_uka_user() FROM PUBLIC, anon, authenticated;

ALTER FUNCTION public.uka_accept_friend_request(uuid) SET SCHEMA uka_private;
REVOKE EXECUTE ON FUNCTION uka_private.uka_accept_friend_request(uuid) FROM PUBLIC, anon;
CREATE FUNCTION public.uka_accept_friend_request(p_request_id uuid) RETURNS void
 LANGUAGE sql VOLATILE SECURITY INVOKER SET search_path=''
 AS $$ SELECT uka_private.uka_accept_friend_request($1) $$;
REVOKE EXECUTE ON FUNCTION public.uka_accept_friend_request(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uka_accept_friend_request(uuid) TO authenticated, service_role;

ALTER FUNCTION public.uka_decline_friend_request(uuid) SET SCHEMA uka_private;
REVOKE EXECUTE ON FUNCTION uka_private.uka_decline_friend_request(uuid) FROM PUBLIC, anon;
CREATE FUNCTION public.uka_decline_friend_request(p_request_id uuid) RETURNS void
 LANGUAGE sql VOLATILE SECURITY INVOKER SET search_path=''
 AS $$ SELECT uka_private.uka_decline_friend_request($1) $$;
REVOKE EXECUTE ON FUNCTION public.uka_decline_friend_request(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uka_decline_friend_request(uuid) TO authenticated, service_role;
REVOKE EXECUTE ON FUNCTION public.uka_follow_new_friendship() FROM PUBLIC, anon, authenticated;

ALTER FUNCTION public.uka_get_profile_saved_events(uuid) SET SCHEMA uka_private;
REVOKE EXECUTE ON FUNCTION uka_private.uka_get_profile_saved_events(uuid) FROM PUBLIC, anon;
CREATE FUNCTION public.uka_get_profile_saved_events(p_user uuid) RETURNS TABLE(event_id text, created_at timestamp with time zone)
 LANGUAGE sql STABLE SECURITY INVOKER SET search_path=''
 AS $$ SELECT * FROM uka_private.uka_get_profile_saved_events($1) $$;
REVOKE EXECUTE ON FUNCTION public.uka_get_profile_saved_events(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uka_get_profile_saved_events(uuid) TO authenticated, service_role;
ALTER FUNCTION public.uka_is_moderator() SECURITY INVOKER;
REVOKE EXECUTE ON FUNCTION public.uka_is_moderator() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uka_is_moderator() TO authenticated, service_role;

ALTER FUNCTION public.uka_mark_conversation_seen(uuid) SET SCHEMA uka_private;
REVOKE EXECUTE ON FUNCTION uka_private.uka_mark_conversation_seen(uuid) FROM PUBLIC, anon;
CREATE FUNCTION public.uka_mark_conversation_seen(p_friend uuid) RETURNS integer
 LANGUAGE sql VOLATILE SECURITY INVOKER SET search_path=''
 AS $$ SELECT uka_private.uka_mark_conversation_seen($1) $$;
REVOKE EXECUTE ON FUNCTION public.uka_mark_conversation_seen(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uka_mark_conversation_seen(uuid) TO authenticated, service_role;

ALTER FUNCTION public.uka_react_to_message(uuid,text) SET SCHEMA uka_private;
REVOKE EXECUTE ON FUNCTION uka_private.uka_react_to_message(uuid,text) FROM PUBLIC, anon;
CREATE FUNCTION public.uka_react_to_message(p_message uuid, p_emoji text DEFAULT NULL::text) RETURNS jsonb
 LANGUAGE sql VOLATILE SECURITY INVOKER SET search_path=''
 AS $$ SELECT uka_private.uka_react_to_message($1, $2) $$;
REVOKE EXECUTE ON FUNCTION public.uka_react_to_message(uuid,text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uka_react_to_message(uuid,text) TO authenticated, service_role;

ALTER FUNCTION public.uka_review_submission(uuid,boolean) SET SCHEMA uka_private;
REVOKE EXECUTE ON FUNCTION uka_private.uka_review_submission(uuid,boolean) FROM PUBLIC, anon;
CREATE FUNCTION public.uka_review_submission(p_id uuid, p_approve boolean) RETURNS void
 LANGUAGE sql VOLATILE SECURITY INVOKER SET search_path=''
 AS $$ SELECT uka_private.uka_review_submission($1, $2) $$;
REVOKE EXECUTE ON FUNCTION public.uka_review_submission(uuid,boolean) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uka_review_submission(uuid,boolean) TO authenticated, service_role;

ALTER FUNCTION public.uka_send_direct_message(uuid,text,text) SET SCHEMA uka_private;
REVOKE EXECUTE ON FUNCTION uka_private.uka_send_direct_message(uuid,text,text) FROM PUBLIC, anon;
CREATE FUNCTION public.uka_send_direct_message(p_recipient uuid, p_body text DEFAULT NULL::text, p_event_id text DEFAULT NULL::text) RETURNS jsonb
 LANGUAGE sql VOLATILE SECURITY INVOKER SET search_path=''
 AS $$ SELECT uka_private.uka_send_direct_message($1, $2, $3) $$;
REVOKE EXECUTE ON FUNCTION public.uka_send_direct_message(uuid,text,text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uka_send_direct_message(uuid,text,text) TO authenticated, service_role;

ALTER FUNCTION public.uka_send_friend_request(uuid) SET SCHEMA uka_private;
REVOKE EXECUTE ON FUNCTION uka_private.uka_send_friend_request(uuid) FROM PUBLIC, anon;
CREATE FUNCTION public.uka_send_friend_request(p_receiver uuid) RETURNS uuid
 LANGUAGE sql VOLATILE SECURITY INVOKER SET search_path=''
 AS $$ SELECT uka_private.uka_send_friend_request($1) $$;
REVOKE EXECUTE ON FUNCTION public.uka_send_friend_request(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uka_send_friend_request(uuid) TO authenticated, service_role;

-- Evaluate the signed-in user once per statement in existing ownership checks.
ALTER POLICY chat_preferences_delete_own ON public.chat_preferences USING ((user_id = (SELECT auth.uid())));
ALTER POLICY chat_preferences_insert_own ON public.chat_preferences WITH CHECK ((user_id = (SELECT auth.uid())));
ALTER POLICY chat_preferences_read_own ON public.chat_preferences USING ((user_id = (SELECT auth.uid())));
ALTER POLICY chat_preferences_update_own ON public.chat_preferences USING ((user_id = (SELECT auth.uid()))) WITH CHECK ((user_id = (SELECT auth.uid())));
ALTER POLICY direct_message_reactions_read_participants ON public.direct_message_reactions USING ((EXISTS ( SELECT 1
   FROM direct_messages m
  WHERE ((m.id = direct_message_reactions.message_id) AND ((m.sender_id = (SELECT auth.uid())) OR (m.recipient_id = (SELECT auth.uid())))))));
ALTER POLICY direct_messages_read_participants ON public.direct_messages USING ((((SELECT auth.uid()) = sender_id) OR ((SELECT auth.uid()) = recipient_id)));
ALTER POLICY event_comments_delete ON public.event_comments USING ((user_id = (SELECT auth.uid())));
ALTER POLICY event_comments_insert ON public.event_comments WITH CHECK ((user_id = (SELECT auth.uid())));
ALTER POLICY event_comments_update ON public.event_comments USING ((user_id = (SELECT auth.uid()))) WITH CHECK ((user_id = (SELECT auth.uid())));
ALTER POLICY event_likes_delete ON public.event_likes USING ((user_id = (SELECT auth.uid())));
ALTER POLICY event_likes_insert ON public.event_likes WITH CHECK ((user_id = (SELECT auth.uid())));
ALTER POLICY event_shares_insert ON public.event_shares WITH CHECK (((sender_id = (SELECT auth.uid())) AND (EXISTS ( SELECT 1
   FROM friendships f
  WHERE (((f.user_a = (SELECT auth.uid())) AND (f.user_b = event_shares.recipient_id)) OR ((f.user_b = (SELECT auth.uid())) AND (f.user_a = event_shares.recipient_id)))))));
ALTER POLICY event_shares_read ON public.event_shares USING (((sender_id = (SELECT auth.uid())) OR (recipient_id = (SELECT auth.uid()))));
ALTER POLICY event_shares_update ON public.event_shares USING ((recipient_id = (SELECT auth.uid()))) WITH CHECK ((recipient_id = (SELECT auth.uid())));
ALTER POLICY friend_requests_delete ON public.friend_requests USING (((sender_id = (SELECT auth.uid())) OR (receiver_id = (SELECT auth.uid()))));
ALTER POLICY friend_requests_read ON public.friend_requests USING (((sender_id = (SELECT auth.uid())) OR (receiver_id = (SELECT auth.uid()))));
ALTER POLICY friendships_delete ON public.friendships USING (((user_a = (SELECT auth.uid())) OR (user_b = (SELECT auth.uid()))));
ALTER POLICY friendships_read ON public.friendships USING (((user_a = (SELECT auth.uid())) OR (user_b = (SELECT auth.uid()))));
ALTER POLICY profile_follows_delete_own ON public.profile_follows USING ((follower_id = (SELECT auth.uid())));
ALTER POLICY profile_follows_insert_own ON public.profile_follows WITH CHECK ((follower_id = (SELECT auth.uid())));
ALTER POLICY profiles_insert_own ON public.profiles WITH CHECK ((id = (SELECT auth.uid())));
ALTER POLICY profiles_update_own ON public.profiles USING ((id = (SELECT auth.uid()))) WITH CHECK ((id = (SELECT auth.uid())));
DROP POLICY admin_edits_write ON public.uka_admin_event_edits;
CREATE POLICY admin_edits_write_insert ON public.uka_admin_event_edits FOR INSERT TO authenticated WITH CHECK ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid)))));
CREATE POLICY admin_edits_write_update ON public.uka_admin_event_edits FOR UPDATE TO authenticated USING ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid)))));
CREATE POLICY admin_edits_write_delete ON public.uka_admin_event_edits FOR DELETE TO authenticated USING ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid)))));
DROP POLICY admin_events_write ON public.uka_admin_events;
CREATE POLICY admin_events_write_insert ON public.uka_admin_events FOR INSERT TO authenticated WITH CHECK ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid)))));
CREATE POLICY admin_events_write_update ON public.uka_admin_events FOR UPDATE TO authenticated USING ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid)))));
CREATE POLICY admin_events_write_delete ON public.uka_admin_events FOR DELETE TO authenticated USING ((EXISTS ( SELECT 1
   FROM uka_moderators
  WHERE (uka_moderators.user_id = ( SELECT auth.uid() AS uid)))));
ALTER POLICY favorites_delete_own ON public.user_favorites USING ((user_id = (SELECT auth.uid())));
ALTER POLICY favorites_insert_own ON public.user_favorites WITH CHECK ((user_id = (SELECT auth.uid())));
ALTER POLICY favorites_read_own ON public.user_favorites USING ((user_id = (SELECT auth.uid())));
ALTER POLICY favorites_update_own ON public.user_favorites USING ((user_id = (SELECT auth.uid()))) WITH CHECK ((user_id = (SELECT auth.uid())));
CREATE INDEX chat_preferences_friend_id_fk_idx ON public.chat_preferences (friend_id);
CREATE INDEX direct_message_reactions_user_id_fk_idx ON public.direct_message_reactions (user_id);
CREATE INDEX event_comments_user_id_fk_idx ON public.event_comments (user_id);
CREATE INDEX event_shares_sender_id_fk_idx ON public.event_shares (sender_id);
CREATE INDEX event_submissions_submitted_by_fk_idx ON public.event_submissions (submitted_by);
CREATE INDEX event_submissions_reviewed_by_fk_idx ON public.event_submissions (reviewed_by);

DO $verify$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_proc WHERE pronamespace='public'::regnamespace AND prosecdef AND
    (has_function_privilege('anon',oid,'execute') OR has_function_privilege('authenticated',oid,'execute')))
 THEN RAISE EXCEPTION 'Unexpected privileged RPC grant'; END IF;
 IF (SELECT count(*) FROM public.public_approved_submissions) <>
    (SELECT count(*) FROM public.event_submissions WHERE status='approved')
 THEN RAISE EXCEPTION 'Publication mismatch'; END IF;
END $verify$;
NOTIFY pgrst,'reload schema';
