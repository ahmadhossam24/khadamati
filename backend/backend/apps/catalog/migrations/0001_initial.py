from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.CreateModel(name='Service', fields=[
        ('id',models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('name',models.CharField(max_length=120)), ('slug',models.SlugField(max_length=120, unique=True)),
        ('short_description',models.CharField(max_length=300)), ('description',models.TextField()),
        ('icon_key',models.CharField(blank=True,max_length=40)), ('cover_image',models.ImageField(blank=True,upload_to='services/')),
        ('is_published',models.BooleanField(default=False)), ('display_order',models.PositiveIntegerField(default=0)),
        ('created_at',models.DateTimeField(auto_now_add=True)), ('updated_at',models.DateTimeField(auto_now=True)),
    ], options={'ordering':['display_order','id']})]
