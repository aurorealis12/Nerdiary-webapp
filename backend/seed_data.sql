-- Przykładowe dane do wszystkich tabel z bazy danych Django
-- Wygenerowano: 2026-12-03

BEGIN;

-- 1. django_content_type (zgodnie ze zrzutem, jeśli puste)
INSERT INTO public.django_content_type (id, app_label, model) VALUES
(1, 'admin', 'logentry'),
(2, 'auth', 'group'),
(3, 'auth', 'permission'),
(4, 'contenttypes', 'contenttype'),
(5, 'sessions', 'session'),
(6, 'accounts', 'user'),
(7, 'library', 'bookdetails'),
(8, 'library', 'collection'),
(9, 'library', 'collectionentry'),
(10, 'library', 'credit'),
(11, 'library', 'episode'),
(12, 'library', 'franchise'),
(13, 'library', 'gamedetails'),
(14, 'library', 'genre'),
(15, 'library', 'libraryentry'),
(16, 'library', 'moviedetails'),
(17, 'library', 'person'),
(18, 'library', 'platform'),
(19, 'library', 'recommendation'),
(20, 'library', 'season'),
(21, 'library', 'seriesdetails'),
(22, 'library', 'tag'),
(23, 'library', 'work')
ON CONFLICT (id) DO NOTHING;

-- 2. auth_permission
INSERT INTO public.auth_permission (id, name, content_type_id, codename) VALUES
(1, 'Can add log entry', 1, 'add_logentry'),
(25, 'Can add work', 23, 'add_work'),
(85, 'Can add library entry', 15, 'add_libraryentry')
ON CONFLICT (id) DO NOTHING;

-- 3. auth_group
INSERT INTO public.auth_group (id, name) VALUES
(1, 'Moderatorzy'),
(2, 'Recenzenci');

-- 4. auth_group_permissions
INSERT INTO public.auth_group_permissions (id, group_id, permission_id) VALUES
(1, 1, 25),
(2, 2, 85);

-- 5. accounts_user
INSERT INTO public.accounts_user (id, password, last_login, is_superuser, username, first_name, last_name, is_staff, is_active, date_joined, email, country) VALUES
(1, 'pbkdf2_sha256$870000$test$hash1=', '2026-12-03 18:00:00+00', true, 'admin', 'Jan', 'Kowalski', true, true, '2026-12-01 10:00:00+00', 'admin@example.com', 'Poland'),
(2, 'pbkdf2_sha256$870000$test$hash2=', '2026-12-03 19:00:00+00', false, 'anna_nowak', 'Anna', 'Nowak', false, true, '2026-12-02 12:30:00+00', 'anna@example.com', 'Poland'),
(3, 'pbkdf2_sha256$870000$test$hash3=', NULL, false, 'piotr_z', 'Piotr', 'Zieliński', false, true, '2026-12-02 15:45:00+00', 'piotr@example.com', 'Germany');

-- 6. accounts_user_groups
INSERT INTO public.accounts_user_groups (id, user_id, group_id) VALUES
(1, 1, 1),
(2, 2, 2);

-- 7. accounts_user_user_permissions
INSERT INTO public.accounts_user_user_permissions (id, user_id, permission_id) VALUES
(1, 2, 25);

-- 8. django_admin_log
INSERT INTO public.django_admin_log (id, action_time, object_id, object_repr, action_flag, change_message, content_type_id, user_id) VALUES
(1, '2026-12-03 18:05:00+00', '1', 'Władca Pierścieni: Drużyna Pierścienia', 1, '[{"added": {}}]', 23, 1);

-- 9. django_session
INSERT INTO public.django_session (session_key, session_data, expire_date) VALUES
('xyz123sessionkey4567890abcdef1234567890', 'eyJfaWQiOiIxIn0:1tK000:fake_session_data_signature', '2026-12-17 18:00:00+00');

-- 10. django_migrations (dodatkowy wpis testowy, jeśli tabela jest pusta)
INSERT INTO public.django_migrations (id, app, name, applied) VALUES
(22, 'library', '0003_seed_data', '2026-12-03 20:55:00+00')
ON CONFLICT (id) DO NOTHING;

-- 11. library_genre
INSERT INTO public.library_genre (id, name) VALUES
(1, 'Fantasy'),
(2, 'Science Fiction'),
(3, 'Akcja'),
(4, 'RPG'),
(5, 'Dramat');

-- 12. library_franchise
INSERT INTO public.library_franchise (id, name) VALUES
(1, 'Śródziemie'),
(2, 'Wiedźmin'),
(3, 'Incepcja Universe');

-- 13. library_collection
INSERT INTO public.library_collection (id, name, kind) VALUES
(1, 'Trylogia Władcy Pierścieni', 'SERIES'),
(2, 'Klasyka Sci-Fi', 'CURATED');

-- 14. library_collection_franchises
INSERT INTO public.library_collection_franchises (id, collection_id, franchise_id) VALUES
(1, 1, 1),
(2, 2, 3);

-- 15. library_person
INSERT INTO public.library_person (id, first_name, last_name, country) VALUES
(1, 'J.R.R.', 'Tolkien', 'United Kingdom'),
(2, 'Christopher', 'Nolan', 'United Kingdom'),
(3, 'Andrzej', 'Sapkowski', 'Poland'),
(4, 'Vince', 'Gilligan', 'United States');

-- 16. library_platform
INSERT INTO public.library_platform (id, name) VALUES
(1, 'PC'),
(2, 'PlayStation 5'),
(3, 'Xbox Series X');

-- 17. library_work
INSERT INTO public.library_work (id, title, original_title, media_type, release_date, description, tagline, cover, created_by_id) VALUES
(1, 'Władca Pierścieni: Drużyna Pierścienia', 'The Fellowship of the Ring', 'BOOK', '1954-07-29', 'Początek wielkiej wyprawy do Góry Przeznaczenia.', 'Jeden Pierścień, by wszystkimi rządzić.', 'covers/lotr1.jpg', 1),
(2, 'Incepcja', 'Inception', 'MOVIE', '2010-07-16', 'Złodziej wkrada się do podświadomości przez sny.', 'Twój umysł to miejsce zbrodni.', 'covers/inception.jpg', 1),
(3, 'Wiedźmin 3: Dziki Gon', 'The Witcher 3: Wild Hunt', 'GAME', '2015-05-19', 'Geralt z Rivii poszukuje Ciri w świecie ogarniętym wojną.', 'Zabijaj potwory.', 'covers/witcher3.jpg', 2),
(4, 'Breaking Bad', 'Breaking Bad', 'SERIES', '2008-01-20', 'Nauczyciel chemii zaczyna produkować metamfetaminę.', 'Zmień się.', 'covers/bb.jpg', 1);

-- 18. library_work_genres
INSERT INTO public.library_work_genres (id, work_id, genre_id) VALUES
(1, 1, 1),
(2, 2, 2),
(3, 2, 3),
(4, 3, 1),
(5, 3, 4),
(6, 4, 5);

-- 19. library_collectionentry
INSERT INTO public.library_collectionentry (id, "position", collection_id, work_id) VALUES
(1, '1', 1, 1),
(2, '1', 2, 2);

-- 20. library_credit
INSERT INTO public.library_credit (id, role, work_id, person_id) VALUES
(1, 'AUTHOR', 1, 1),
(2, 'DIRECTOR', 2, 2),
(3, 'WRITER', 3, 3),
(4, 'CREATOR', 4, 4);

-- 21. library_bookdetails
INSERT INTO public.library_bookdetails (work_id, page_count, isbn, volume_number) VALUES
(1, 423, '978-83-7301-001-7', 1);

-- 22. library_moviedetails
INSERT INTO public.library_moviedetails (work_id, duration_minutes) VALUES
(2, 148);

-- 23. library_gamedetails
INSERT INTO public.library_gamedetails (work_id) VALUES
(3);

-- 24. library_gamedetails_platforms
INSERT INTO public.library_gamedetails_platforms (id, gamedetails_id, platform_id) VALUES
(1, 3, 1),
(2, 3, 2),
(3, 3, 3);

-- 25. library_seriesdetails
INSERT INTO public.library_seriesdetails (work_id, season_count) VALUES
(4, 5);

-- 26. library_season
INSERT INTO public.library_season (id, number, title, series_id) VALUES
(1, 1, 'Sezon 1', 4),
(2, 2, 'Sezon 2', 4);

-- 27. library_episode
INSERT INTO public.library_episode (id, number, title, season_id) VALUES
(1, 1, 'Pilot', 1),
(2, 2, 'Cat''s in the Bag...', 1),
(3, 1, 'Seven Thirty-Seven', 2);

-- 28. library_tag
INSERT INTO public.library_tag (id, name, owner_id) VALUES
(1, 'ulubione', 1),
(2, 'do-nadrobienia', 2);

-- 29. library_libraryentry
INSERT INTO public.library_libraryentry (id, status, rating, progress, review, added_at, started_on, finished_on, user_id, work_id) VALUES
(1, 'COMPLETED', 5, 100, 'Arcydzieło literatury fantasy!', '2026-12-01 11:00:00+00', '2026-11-01', '2026-11-28', 1, 1),
(2, 'IN_PROGRESS', 4, 60, 'Świetna gra, ogromny świat.', '2026-12-02 16:00:00+00', '2026-11-15', NULL, 2, 3);

-- 30. library_libraryentry_tags
INSERT INTO public.library_libraryentry_tags (id, libraryentry_id, tag_id) VALUES
(1, 1, 1),
(2, 2, 2);

-- 31. library_recommendation
INSERT INTO public.library_recommendation (id, message, created_at, read_at, recipient_id, sender_id, work_id) VALUES
(1, 'Musisz to obejrzeć, niesamowity klimat!', '2026-12-03 19:30:00+00', NULL, 2, 1, 2),
(2, 'Sprawdź tę grę, jak skończysz książkę.', '2026-12-03 20:00:00+00', '2026-12-03 20:10:00+00', 1, 2, 3);

-- Aktualizacja sekwencji (IDENTITY), aby kolejne inserty z aplikacji nie powodowały konfliktów ID
SELECT setval('public.auth_group_id_seq', (SELECT MAX(id) FROM public.auth_group));
SELECT setval('public.auth_group_permissions_id_seq', (SELECT MAX(id) FROM public.auth_group_permissions));
SELECT setval('public.accounts_user_id_seq', (SELECT MAX(id) FROM public.accounts_user));
SELECT setval('public.accounts_user_groups_id_seq', (SELECT MAX(id) FROM public.accounts_user_groups));
SELECT setval('public.accounts_user_user_permissions_id_seq', (SELECT MAX(id) FROM public.accounts_user_user_permissions));
SELECT setval('public.django_admin_log_id_seq', (SELECT MAX(id) FROM public.django_admin_log));
SELECT setval('public.library_genre_id_seq', (SELECT MAX(id) FROM public.library_genre));
SELECT setval('public.library_franchise_id_seq', (SELECT MAX(id) FROM public.library_franchise));
SELECT setval('public.library_collection_id_seq', (SELECT MAX(id) FROM public.library_collection));
SELECT setval('public.library_collection_franchises_id_seq', (SELECT MAX(id) FROM public.library_collection_franchises));
SELECT setval('public.library_person_id_seq', (SELECT MAX(id) FROM public.library_person));
SELECT setval('public.library_platform_id_seq', (SELECT MAX(id) FROM public.library_platform));
SELECT setval('public.library_work_id_seq', (SELECT MAX(id) FROM public.library_work));
SELECT setval('public.library_work_genres_id_seq', (SELECT MAX(id) FROM public.library_work_genres));
SELECT setval('public.library_collectionentry_id_seq', (SELECT MAX(id) FROM public.library_collectionentry));
SELECT setval('public.library_credit_id_seq', (SELECT MAX(id) FROM public.library_credit));
SELECT setval('public.library_gamedetails_platforms_id_seq', (SELECT MAX(id) FROM public.library_gamedetails_platforms));
SELECT setval('public.library_season_id_seq', (SELECT MAX(id) FROM public.library_season));
SELECT setval('public.library_episode_id_seq', (SELECT MAX(id) FROM public.library_episode));
SELECT setval('public.library_tag_id_seq', (SELECT MAX(id) FROM public.library_tag));
SELECT setval('public.library_libraryentry_id_seq', (SELECT MAX(id) FROM public.library_libraryentry));
SELECT setval('public.library_libraryentry_tags_id_seq', (SELECT MAX(id) FROM public.library_libraryentry_tags));
SELECT setval('public.library_recommendation_id_seq', (SELECT MAX(id) FROM public.library_recommendation));

COMMIT;
