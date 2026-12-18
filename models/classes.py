import threading

from database.operations.llm_models import get_or_create_model


class BaseLLM:
    def __init__(self, model, name, provider):
        self.model = model
        self.name = name
        self.provider = provider
        self._model_id = None
        self._model_id_lock = threading.Lock()

    @property
    def model_id(self):
        with self._model_id_lock:
            if self._model_id is None:
                self._model_id = get_or_create_model(
                    provider=self.provider,
                    name=self.name,
                )
            return self._model_id

    @model_id.setter
    def model_id(self, value):
        with self._model_id_lock:
            self._model_id = value

    def register(self):
        return self.model_id
