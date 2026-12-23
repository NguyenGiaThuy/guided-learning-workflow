using JobRunner;
using NUnit.Framework;

public class WorkerTests
{
    [Test]
    public void Picks()
    {
        var shorter = new Queue { Waiting = 2f };
        var longer = new Queue { Waiting = 5f };
        Assert.AreSame(shorter, new Worker().FindQueue(new[] { longer, shorter }));
    }

    [Test]
    public void Drains()
    {
        var queue = new Queue { Waiting = 1f };
        new Worker().Drain(queue, 10f);
        Assert.AreEqual(0f, queue.Waiting);
    }

    [Test]
    [Explicit("Owner")]
    public void Pauses()
    {
        var worker = new Worker { Capacity = 0f };
        Assert.IsTrue(worker.NeedsPause());
        worker.Capacity = 4f;
        Assert.IsTrue(worker.NeedsPause());
        worker.Capacity = 5f;
        Assert.IsFalse(worker.NeedsPause());
    }
}
