from django.core.management.base import BaseCommand

from items.ai import apply_attributes, extract_attributes
from items.embeddings import embed_report
from items.models import ItemReport


class Command(BaseCommand):
    help = "Backfill Gemini attributes and CLIP embeddings for existing reports."

    def add_arguments(self, parser):
        parser.add_argument("--embeddings-only", action="store_true")
        parser.add_argument("--ai-only", action="store_true")

    def handle(self, *args, **options):
        do_ai = not options["embeddings_only"]
        do_embeddings = not options["ai_only"]
        updated = 0
        for report in ItemReport.objects.select_related("category").iterator():
            fields = []
            if do_ai and report.image and not report.ai_attributes:
                attributes = extract_attributes(report.image)
                if attributes:
                    report.ai_attributes = attributes
                    apply_attributes(report, attributes)
                    fields.extend(
                        ["ai_attributes", "title", "description", "color", "brand", "category"]
                    )
            if do_embeddings and not report.embedding:
                vector = embed_report(report)
                if vector:
                    report.embedding = vector
                    fields.append("embedding")
            if fields:
                report.save(update_fields=list(dict.fromkeys(fields)) + ["updated_at"])
                updated += 1
        self.stdout.write(self.style.SUCCESS(f"Updated {updated} report(s)."))
