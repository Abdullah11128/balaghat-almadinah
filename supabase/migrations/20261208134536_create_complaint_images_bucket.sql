-- حاوية خاصة لصور البلاغات. بلا سياسات وصول، فلا يقرأ منها ولا يكتب فيها إلا خادم التطبيق بمفتاحه السري.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('complaint-images', 'complaint-images', false, 5242880, array['image/jpeg']);
