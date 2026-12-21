from freelancer_bot.storage.bid_history import BidHistoryStore


class BidManager:
    def __init__(self, client, user_id, store=None):
        self.client = client
        self.user_id = user_id
        self.store = store or BidHistoryStore()

    def sync(self):
        return self.store.sync_outcomes(self.client, self.user_id)

    def my_bids(self, limit=100):
        return (self.client.get_my_bids(self.user_id, limit=limit).get("bids") or [])

    def update_bid(self, bid_id, **fields):
        return self.client.update_bid(bid_id, **fields)

    def retract_bid(self, bid_id):
        result = self.client.retract_bid(bid_id)
        self.store.update_status(bid_id, "retracted")
        return result

    def threads(self, limit=20, unread_only=False):
        result = self.client.get_threads(limit=limit, unread_only=unread_only)
        return result.get("threads") or []

    def unread_count(self, limit=20):
        threads = self.threads(limit=limit)
        return sum(int(t.get("message_unread_count") or 0) for t in threads)

    def messages(self, thread_id, limit=20):
        return (self.client.get_messages(thread_id, limit=limit).get("messages") or [])

    def user_profile(self, user_id):
        return self.client.get_user(user_id)
