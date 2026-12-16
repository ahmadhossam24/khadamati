from django.core.management.base import BaseCommand
from apps.catalog.models import Service

class Command(BaseCommand):
    help = 'Create missing reference services; never overwrite existing services.'
    def handle(self,*args,**options):
        for order,(slug,name,short,icon) in enumerate([
            ('plumbing','Plumbing Services','Repairs, leaks and plumbing maintenance.','wrench'),
            ('electrical','Electrical','Electrical repairs and installations.','bolt'),
            ('security','Security','Security systems and maintenance.','shield'),
            ('maintenance','General Maintenance','General home and business repairs.','tools'),
        ]):
            obj,created=Service.objects.get_or_create(slug=slug, defaults=dict(name=name,short_description=short,description=short,icon_key=icon,display_order=order,is_published=True))
            self.stdout.write(f'{obj.slug}: {"created" if created else "unchanged"}')
