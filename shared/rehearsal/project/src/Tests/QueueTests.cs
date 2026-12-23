using JobRunner;
using NUnit.Framework;

public class QueueTests
{
    [Test]
    [Explicit("Owner")]
    public void Spends()
    {
        var queue = new Queue { Credit = 3f };
        queue.Spend(2f);
        Assert.AreEqual(1f, queue.Credit);
        queue.Spend(2f);
        Assert.AreEqual(0f, queue.Credit);
    }

    [Test]
    [Explicit("Owner")]
    public void Ranks()
    {
        var queue = new Queue();
        Assert.AreEqual(1f, queue.PriorityAt(0f));
        Assert.AreEqual(0f, queue.PriorityAt(queue.MaxAge));
        queue.Credit = 0f;
        Assert.AreEqual(0f, queue.PriorityAt(0f));
    }
}
