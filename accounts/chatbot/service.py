from django.conf import settings
from django.urls import reverse
from django.utils import formats

from announcements.models import Announcement, AnnouncementRequirementImage, InclusionRecord


SESSION_ANNOUNCEMENT_KEY = "chatbot_announcement_id"


class ChatbotResponseService:
    def __init__(self, *, senior, session, language="en"):
        self.senior = senior
        self.session = session
        self.language = "en" if language == "en" else "fil"

    def clear(self):
        self.session.pop(SESSION_ANNOUNCEMENT_KEY, None)

    def welcome(self):
        return {
            "success": True,
            "response_type": "welcome",
            "message": self._t(
                "Kumusta! Matutulungan ko kayong tingnan ang pinakabagong benepisyo, status sa listahan, iskedyul ng payout, at mga kailangang dokumento.",
                "Hello! I can help you check the latest benefits, inclusion status, payout schedule, and required documents.",
            ),
            "suggested_actions": self._primary_actions(),
        }

    def build(self, intents, *, classification_source="local"):
        if not intents or "unsupported" in intents:
            return self.fallback(classification_source=classification_source)
        if len(intents) > 1:
            cards = []
            messages = []
            actions = []
            for intent in intents[:3]:
                result = self._build_one(intent)
                cards.extend(result.get("cards", []))
                if result.get("message"):
                    messages.append(result["message"])
                actions.extend(result.get("suggested_actions", []))
            return {
                "success": True,
                "response_type": "combined",
                "intents": list(intents[:3]),
                "message": " ".join(dict.fromkeys(messages)),
                "cards": cards,
                "suggested_actions": self._dedupe_actions(actions),
                "classification_source": classification_source,
            }
        result = self._build_one(intents[0])
        result["classification_source"] = classification_source
        return result

    def fallback(self, *, classification_source="local"):
        return {
            "success": True,
            "response_type": "clarification",
            "intent": "unsupported",
            "message": self._t(
                "Hindi ko pa maunawaan ang tanong. Maaari pa rin ninyong tingnan ang inyong benepisyo gamit ang mga pagpipilian sa ibaba.",
                "I'm having trouble understanding your question right now. You can still check your benefits using the options below.",
            ),
            "suggested_actions": self._primary_actions(),
            "classification_source": classification_source,
        }

    def privacy_rephrase(self):
        return {
            "success": True,
            "response_type": "clarification",
            "intent": "privacy_rephrase",
            "message": self._t(
                "Para sa inyong privacy, huwag maglagay ng pangalan, Senior ID, numero ng telepono, address, o ibang personal na impormasyon. Pakisubukang muli gamit ang pangkalahatang tanong.",
                "For your privacy, please do not enter a name, Senior ID, phone number, address, or other personal information. Try again with a general question.",
            ),
            "suggested_actions": self._primary_actions(),
            "classification_source": "local",
        }

    def clarification(self):
        return {
            "success": True,
            "response_type": "clarification",
            "intent": "clarification",
            "message": self._t(
                "Aling impormasyon ang gusto ninyong tingnan?",
                "Which information would you like to check?",
            ),
            "suggested_actions": self._primary_actions(),
        }

    def _build_one(self, intent):
        if intent == "latest_announcement":
            return self._latest_announcement()
        if intent == "previous_announcements":
            return self._previous_announcements()
        if intent == "assistance":
            return self._assistance()

        announcement = self._context_announcement()
        if not announcement:
            return self._no_announcement(intent)
        builders = {
            "inclusion_status": self._inclusion,
            "requirements_summary": self._requirements_summary,
            "senior_requirements": lambda post: self._requirements(post, "senior"),
            "proxy_requirements": lambda post: self._requirements(post, "proxy"),
            "payout_summary": self._payout_summary,
            "payout_date": lambda post: self._single_payout(post, "date"),
            "payout_time": lambda post: self._single_payout(post, "time"),
            "payout_venue": lambda post: self._single_payout(post, "venue"),
            "benefit_amount": lambda post: self._single_payout(post, "amount"),
            "deadline": lambda post: self._single_payout(post, "deadline"),
        }
        builder = builders.get(intent)
        return builder(announcement) if builder else self.fallback()

    def _published(self):
        return Announcement.objects.published().select_related("benefit")

    def _latest_benefit(self):
        return self._published().filter(post_type="main", benefit__isnull=False).first()

    def _context_announcement(self):
        announcement_id = self.session.get(SESSION_ANNOUNCEMENT_KEY)
        post = self._published().filter(pk=announcement_id).first() if announcement_id else None
        if post is None:
            post = self._latest_benefit()
            if post:
                self.session[SESSION_ANNOUNCEMENT_KEY] = post.pk
            else:
                self.session.pop(SESSION_ANNOUNCEMENT_KEY, None)
        return post

    def _latest_announcement(self):
        post = self._latest_benefit()
        if not post:
            return self._no_announcement("latest_announcement")
        self.session[SESSION_ANNOUNCEMENT_KEY] = post.pk
        return {
            "success": True,
            "response_type": "announcement",
            "intent": "latest_announcement",
            "message": self._t("Narito ang pinakabagong benepisyong anunsiyo.", "Here is the latest benefit announcement."),
            "cards": [self._announcement_card(post)],
            "suggested_actions": self._context_actions(post),
        }

    def _previous_announcements(self):
        posts = list(self._published().filter(post_type="main", benefit__isnull=False)[:3])
        if not posts:
            return self._no_announcement("previous_announcements")
        return {
            "success": True,
            "response_type": "announcement_list",
            "intent": "previous_announcements",
            "message": self._t("Narito ang mga pinakahuling benepisyong anunsiyo.", "Here are the most recent benefit announcements."),
            "cards": [self._announcement_card(post, compact=True) for post in posts],
            "suggested_actions": self._primary_actions(),
        }

    def _announcement_card(self, post, compact=False):
        return {
            "type": "announcement",
            "announcement_id": post.pk,
            "title": post.title,
            "benefit_program": post.benefit.name if post.benefit_id else "",
            "publication_date": self._date(post.publish_date),
            "payout_date": self._date(post.payout_date) if post.payout_date else "",
            "amount": self._money(post.amount) if post.amount is not None else "",
            "poster_url": reverse("accounts:announcement_photo", args=[post.pk]) if post.photo else "",
            "detail_url": f'{reverse("accounts:announcements")}?post={post.pk}',
            "compact": compact,
        }

    def _inclusion(self, post):
        if not post.list_file:
            status = "unavailable"
            title = self._t("Hindi available ang status sa listahan", "Inclusion status unavailable")
            message = self._t(
                "Walang indibidwal na listahan ng benepisyaryo para sa anunsiyong ito.",
                "This announcement does not currently provide an individual beneficiaries list.",
            )
        elif InclusionRecord.objects.filter(announcement=post, senior=self.senior).exists():
            status = "included"
            title = self._t("Kasama", "Included")
            program = post.benefit.name if post.benefit_id else post.title
            message = self._t(
                f"Kasama kayo sa listahan ng benepisyaryo para sa {program}.",
                f"You are included in the beneficiaries list for {program}.",
            )
        else:
            status = "not_listed"
            title = self._t("Wala sa listahan", "Not listed")
            message = self._t(
                "Hindi nakalista ang inyong account sa anunsiyong ito. Makipag-ugnayan sa OSCA kung kailangan ng paglilinaw.",
                "Your account is not listed for this announcement. Please contact OSCA if you need clarification.",
            )
        return {
            "success": True,
            "response_type": "inclusion",
            "intent": "inclusion_status",
            "message": message,
            "cards": [{"type": "inclusion", "status": status, "title": title, "announcement_title": post.title}],
            "suggested_actions": self._context_actions(post, exclude={"inclusion_status"}),
        }

    def _requirements_summary(self, post):
        senior = self._requirements_data(post, "senior")
        proxy = self._requirements_data(post, "proxy")
        return {
            "success": True,
            "response_type": "requirements",
            "intent": "requirements_summary",
            "message": self._t("Narito ang mga nakatalang kailangang dokumento.", "Here are the recorded document requirements."),
            "cards": [{"type": "requirements", "title": post.title, "groups": [senior, proxy]}],
            "suggested_actions": self._context_actions(post, exclude={"requirements_summary", "senior_requirements", "proxy_requirements"}),
        }

    def _requirements(self, post, audience):
        group = self._requirements_data(post, audience)
        return {
            "success": True,
            "response_type": "requirements",
            "intent": f"{audience}_requirements",
            "message": self._t("Narito ang nakatalang mga kailangan.", "Here are the recorded requirements."),
            "cards": [{"type": "requirements", "title": post.title, "groups": [group]}],
            "suggested_actions": self._context_actions(post, exclude={f"{audience}_requirements"}),
        }

    def _requirements_data(self, post, audience):
        source = post.required_documents if audience == "senior" else post.proxy_requirements
        names = [line.strip() for line in source.splitlines() if line.strip()]
        references = {
            item.requirement_text: item
            for item in AnnouncementRequirementImage.objects.filter(announcement=post, audience=audience)
        }
        items = [{
            "name": name,
            "reference_url": reverse("accounts:requirement_reference", args=[post.pk, references[name].pk]) if name in references else "",
        } for name in names]
        return {
            "audience": audience,
            "label": self._t("Para sa Senior", "For Senior") if audience == "senior" else self._t("Para sa Proxy", "For Proxy"),
            "items": items,
            "empty_message": self._t("Walang nakatalang requirements. Mangyaring kumpirmahin sa OSCA.", "No requirements are recorded. Please confirm with OSCA."),
        }

    def _payout_summary(self, post):
        rows = [self._payout_row(post, key) for key in ("date", "time", "venue", "amount", "deadline")]
        return {
            "success": True,
            "response_type": "payout",
            "intent": "payout_summary",
            "message": self._t("Narito ang nakatalang detalye ng payout.", "Here are the recorded payout details."),
            "cards": [{"type": "payout", "title": post.title, "rows": rows}],
            "suggested_actions": self._context_actions(post, exclude={"payout_summary"}),
        }

    def _single_payout(self, post, key):
        row = self._payout_row(post, key)
        return {
            "success": True,
            "response_type": "payout",
            "intent": {"date": "payout_date", "time": "payout_time", "venue": "payout_venue", "amount": "benefit_amount", "deadline": "deadline"}[key],
            "message": row["missing_message"] if not row["value"] else self._t("Narito ang impormasyong nakatala.", "Here is the recorded information."),
            "cards": [{"type": "payout", "title": post.title, "rows": [row]}],
            "suggested_actions": self._context_actions(post),
        }

    def _payout_row(self, post, key):
        values = {
            "date": self._date(post.payout_date) if post.payout_date else "",
            "time": self._time_range(post),
            "venue": post.venue.strip(),
            "amount": self._money(post.amount) if post.amount is not None else "",
            "deadline": self._date(post.deadline) if post.deadline else "",
        }
        labels = {
            "date": self._t("Petsa", "Date"), "time": self._t("Oras", "Time"),
            "venue": self._t("Lugar", "Venue"), "amount": self._t("Halaga", "Amount"),
            "deadline": "Deadline",
        }
        missing = {
            "date": self._t("Hindi pa inaanunsiyo ang petsa ng payout.", "The payout date has not been announced yet."),
            "time": self._t("Hindi pa inaanunsiyo ang oras ng payout.", "The payout time has not been announced yet."),
            "venue": self._t("Hindi pa inaanunsiyo ang lugar ng payout.", "The payout venue has not been announced yet."),
            "amount": self._t("Hindi pa inaanunsiyo ang halaga ng benepisyo.", "The benefit amount has not been announced yet."),
            "deadline": self._t("Walang nakatalang deadline sa anunsiyong ito.", "No deadline is recorded for this announcement."),
        }
        return {"key": key, "label": labels[key], "value": values[key], "missing_message": missing[key]}

    def _assistance(self):
        return {
            "success": True,
            "response_type": "assistance",
            "intent": "assistance",
            "message": self._t(
                f"Makipag-ugnayan sa OSCA Help Desk sa {settings.HELP_DESK_NUMBER}.",
                f"Contact the OSCA Help Desk at {settings.HELP_DESK_NUMBER}.",
            ),
            "cards": [{"type": "assistance", "phone": settings.HELP_DESK_NUMBER, "tel_url": f"tel:{settings.OSCA_HELP_DESK_TEL},{settings.OSCA_HELP_DESK_EXT}"}],
            "suggested_actions": self._primary_actions(),
        }

    def _no_announcement(self, intent):
        self.session.pop(SESSION_ANNOUNCEMENT_KEY, None)
        return {
            "success": True,
            "response_type": "empty",
            "intent": intent,
            "message": self._t("Wala pang available na nailathalang benepisyong anunsiyo.", "There is no published benefit announcement available yet."),
            "suggested_actions": [{"intent": "assistance", "label": self._t("Kailangan ng tulong", "Contact OSCA")}],
        }

    def _context_actions(self, post, exclude=None):
        exclude = exclude or set()
        actions = [
            ("inclusion_status", self._t("Status sa listahan", "Inclusion status")),
            ("requirements_summary", self._t("Mga dokumento", "Documents")),
            ("payout_summary", self._t("Detalye ng payout", "Payout details")),
            ("deadline", "Deadline"),
        ]
        result = [{"intent": key, "label": label} for key, label in actions if key not in exclude]
        result.append({"intent": "open_post", "label": self._t("Tingnan ang anunsiyo", "See post"), "url": f'{reverse("accounts:announcements")}?post={post.pk}'})
        return result

    def _primary_actions(self):
        return [
            {"intent": "latest_announcement", "label": self._t("Ano ang pinakabagong benepisyo?", "What are the latest benefits?")},
            {"intent": "inclusion_status", "label": self._t("Kasama ba ako sa pinakabagong benepisyo?", "Am I included in the latest benefit?")},
            {"intent": "requirements_summary", "label": self._t("Anong mga dokumento ang kailangan kong dalhin?", "What documents should I bring?")},
            {"intent": "payout_summary", "label": self._t("Kailan at saan ang payout?", "When and where is the payout?")},
        ]

    @staticmethod
    def _dedupe_actions(actions):
        seen = set()
        result = []
        for action in actions:
            key = (action.get("intent"), action.get("url"))
            if key not in seen:
                seen.add(key)
                result.append(action)
        return result[:6]

    def _time_range(self, post):
        if not post.payout_start_time or not post.payout_end_time:
            return ""
        return f"{formats.time_format(post.payout_start_time, 'g:i A')}–{formats.time_format(post.payout_end_time, 'g:i A')}"

    @staticmethod
    def _date(value):
        return formats.date_format(value, "F j, Y")

    @staticmethod
    def _money(value):
        return f"₱{value:,.2f}"

    def _t(self, filipino, english):
        return english if self.language == "en" else filipino

