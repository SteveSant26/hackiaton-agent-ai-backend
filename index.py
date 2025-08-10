import traceback
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage


def main():

    try:
        llm = ChatOpenAI(
            model="gpt-5-mini", streaming=True, temperature=0.7, api_key=...  # type: ignore
        )

        messages = [HumanMessage(content="Hola, ¿cómo estás?")]

        for response in llm.stream(messages):
            print("\nRespuesta parcial:")
            print(response.content)
    except Exception:
        traceback.print_exc()


if __name__ == "__main__":
    main()
