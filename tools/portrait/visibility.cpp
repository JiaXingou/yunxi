// Offline cosine-weighted visibility for the actual indexed costume parts.
// Build with c++ -std=c++17 -O3 -pthread visibility.cpp -o visibility
// Input = capture.cjs native little-endian mesh sequences, one file per look.
// Output = one visibility byte per opaque vertex, in material batch order.
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <thread>
#include <vector>

using std::min;
using std::max;
using std::vector;
using uint = std::uint32_t;

struct V {
    float x, y, z;
    float operator[](int i) const { return i == 0 ? x : i == 1 ? y : z; }
    V operator+(V b) const {return {x+b.x,y+b.y,z+b.z};}
    V operator-(V b) const {return {x-b.x,y-b.y,z-b.z};}
    V operator*(float f) const {return {x*f,y*f,z*f};}
    V operator*(V b) const {return {x*b.x,y*b.y,z*b.z};}
    V inverse() const {return {1/x,1/y,1/z};}
    V cross(V b) const {return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    float dot(V b) const {return x*b.x+y*b.y+z*b.z;}
};
static_assert(sizeof(V)==12);
struct Tri {V a,b,c;};
struct Box {
    V lo{99,99,99}, hi{-99,-99,-99};
    void add(V p) {
        lo={min(lo.x,p.x),min(lo.y,p.y),min(lo.z,p.z)};
        hi={max(hi.x,p.x),max(hi.y,p.y),max(hi.z,p.z)};
    }
    bool hit(V p,V inv,float t) const {
        V a=(lo-p)*inv,b=(hi-p)*inv;
        float start=max(max(min(a.x,b.x),min(a.y,b.y)),max(min(a.z,b.z),0.f));
        float end=min(min(max(a.x,b.x),max(a.y,b.y)),min(max(a.z,b.z),t));
        return end>=start;
    }
};
struct Node {Box b; uint start=0,end=0,right=0,axis=0;};

struct BVH {
    vector<Tri> tr;
    vector<Node> tree;
    uint build(uint start,uint end) {
        uint id=tree.size();
        tree.push_back({});
        Box bounds,centres;
        for(uint i=start;i<end;++i){
            const auto& t=tr[i];
            bounds.add(t.a);bounds.add(t.b);bounds.add(t.c);
            centres.add((t.a+t.b+t.c)*(1.f/3));
        }
        V dim=centres.hi-centres.lo;
        uint axis=dim.x>=dim.y && dim.x>=dim.z?0:dim.y>=dim.z?1:2;
        if(end-start<=6 || dim[axis]<1.e-7){
            for(uint i=start;i<end;++i){
                auto& t=tr[i]; t.b=t.b-t.a; t.c=t.c-t.a;
            }
            tree[id]={bounds,start,end,0,0};
            return id;
        }
        float plane=(centres.lo[axis]+centres.hi[axis])*1.5f;
        uint mid=std::partition(tr.begin()+start,tr.begin()+end,
            [=](const Tri& t){return t.a[axis]+t.b[axis]+t.c[axis]<plane;})-tr.begin();
        // Ensure the depth bound even for heavily concentrated ornaments.
        if(8*min(mid-start,end-mid)<end-start) {
            mid=(start+end)/2;
            std::nth_element(tr.begin()+start,tr.begin()+mid,tr.begin()+end,
                [=](const Tri& a,const Tri& b){return (a.a+a.b+a.c)[axis]<(b.a+b.b+b.c)[axis];});
        }
        build(start,mid);
        uint right=build(mid,end);
        tree[id]={bounds,0,0,right,axis};
        return id;
    }
    float trace(V p,V d,V inv,float reach,float bias) const {
        uint stack[128]={0};
        int n=1;
        while(n) {
            uint k=stack[--n];
            const Node& b=tree[k];
            if(!b.b.hit(p,inv,reach))continue;
            if(b.right){
                const bool low=d[b.axis]>0;
                stack[n++]=low?b.right:k+1;
                stack[n++]=low?k+1:b.right;
                continue;
            }
            for(uint i=b.start;i<b.end;i++){
                const Tri& t=tr[i];
                V q=d.cross(t.c);
                float det=t.b.dot(q);
                if(std::abs(det)<1.e-13f)continue;
                V offset=p-t.a;
                float w=1.f/det,u=offset.dot(q)*w;
                if(u<0 || u>1)continue;
                V r=offset.cross(t.b);
                float v=d.dot(r)*w;
                if(v<0 || u+v>1)continue;
                float s=t.c.dot(r)*w;
                if(s>bias && s<reach)reach=s;
            }
        }
        return reach;
    }
};

template<typename T> void read(std::istream& fd,T& t) {
    fd.read(reinterpret_cast<char*>(&t),sizeof(T));
}
template<typename T> void read(std::istream& fd,vector<T>& arr) {
    fd.read(reinterpret_cast<char*>(arr.data()),sizeof(T)*arr.size());
}
struct Mesh {
    uint type=0;
    vector<V> pos,norm;
    vector<uint> faces;
    vector<float> light;
    void filter() {
        // Lightly low-pass the ray estimates on the actual triangle adjacency,
        // preserving geometric seams rather than blurring in screen space.
        vector<float> sum(pos.size()),count(pos.size());
        for(uint iter=0;iter<(type==2?3u:1u);iter++) {
            std::fill(sum.begin(),sum.end(),0);
            std::fill(count.begin(),count.end(),0);
            for(uint k=0;k<faces.size();++k) {
                uint i=faces[k],j=faces[k%3==2?k-2:k+1];
                float w=max(0.f,norm[i].dot(norm[j]));
                sum[i]+=w*light[j];count[i]+=w;
                sum[j]+=w*light[i];count[j]+=w;
            }
            for(uint i=0;i<pos.size();i++)
                if(count[i]>.001)light[i]+=.49f*(sum[i]/count[i]-light[i]);
        }
    }
};

struct Probe {V d,inv;float weight;};
void bake(const std::string& name,uint samples) {
    std::ifstream in;
    in.exceptions(std::ios::failbit|std::ios::badbit);
    in.open(name+".mesh",std::ios::binary);
    BVH scene;
    uint parts;
    read(in,parts);
    if(!parts || parts>128)throw std::runtime_error("Invalid material count");
    vector<Mesh> meshes(parts);
    using Job=std::pair<uint,uint>;
    vector<Job> jobs;
    constexpr uint chunk=128;
    for(uint i=0;i<parts;i++) {
        auto& m=meshes[i];
        uint n,k;read(in,n);read(in,k);read(in,m.type);
        if(n>1000000||k>2000000||m.type>4)throw std::runtime_error("Invalid mesh");
        m.pos.resize(n);m.norm.resize(n);m.faces.resize(3*k);
        read(in,m.pos);read(in,m.norm);read(in,m.faces);
        if(!m.type)continue;
        m.light.resize(n,1.f);
        for(uint j=0;j<n;j+=chunk)jobs.emplace_back(i,j);
        for(uint j=0;j<3*k;j+=3) {
            V a=m.pos.at(m.faces[j]),b=m.pos.at(m.faces[j+1]),c=m.pos.at(m.faces[j+2]);
            V v=(b-a).cross(c-a);
            if(v.dot(v)>1.e-21f)scene.tr.push_back({a,b,c});
        }
    }
    if(scene.tr.empty())throw std::runtime_error("No opaque parts");
    scene.build(0,scene.tr.size());
    vector<Probe> probes;
    // Equal-area spherical Fibonacci quadrature. A weak sky preference puts
    // the deepest contacts under the bangs, clavicles and suspended belt.
    for(uint i=0;i<samples;i++) {
        double a=2.39996322972865*i+.2874;
        float y=float(1.-2.*(i+.5)/samples),r=std::sqrt(1-y*y);
        V d={r*float(std::cos(a)),y,r*float(std::sin(a))};
        probes.push_back({d,d.inverse(),1+.5f*y+.07f*d.z});
    }
    std::atomic_uint cursor(0);
    auto render=[&](){
        for(;;) {
            uint b=cursor++;
            if(b>=jobs.size())return;
            auto [index,start]=jobs[b];auto& m=meshes[index];
            for(uint i=start;i<min(uint(m.pos.size()),start+chunk);i++){
                V n=m.norm[i],p=m.pos[i];
                if(n.dot(n)<.5f)continue;
                float dark[2]={0,0},total[2]={0,0};
                float bias=m.type==2?.000158f:m.type==3?.000072f:.000243f;
                float reach=m.type==2?.127f:m.type==3?.031f:.168f;
                for(auto& e:probes) {
                    float dot=n.dot(e.d);
                    bool inside=dot<0;
                    if((inside&&m.type==2)||std::abs(dot)<.086f)continue;
                    float weight=std::abs(dot)*e.weight;
                    total[inside]+=weight;
                    V from=p+n*(inside?-bias:bias);
                    float r=scene.trace(from,e.d,e.inv,reach,bias)/reach;
                    dark[inside]+=weight*(1-r*r)/(1+2*r*r);
                }
                float occ=dark[0]/max(.001f,total[0]);
                // Skirts and shear-wrapped locks can be wound either way.
                // Select the exposed hemisphere for double-sided materials.
                if(m.type!=2)occ=min(occ,dark[1]/max(.001f,total[1]));
                m.light[i]=1-std::clamp(occ,0.f,1.f);
            }
        }
    };
    vector<std::thread> pool;
    for(uint i=1;i<min(10u,std::thread::hardware_concurrency());i++)pool.emplace_back(render);
    render();
    for(auto& t:pool)t.join();
    std::ofstream out;
    out.exceptions(std::ios::failbit|std::ios::badbit);
    out.open(name+".ao",std::ios::binary);
    for(auto& m:meshes)if(m.type) {
        m.filter();
        for(float a:m.light)out.put(char(std::lround(a*255)));
    }
    std::cout<<name<<"  "<<scene.tr.size()<<" triangles / "<<out.tellp()<<" samples stored\n"<<std::flush;
}
int main(int argc,char** argv) {
    if(argc<3){std::cerr<<"usage: visibility <directions> <base> [base ...]\n";return 1;}
    try {
        uint samples=std::stoul(argv[1]);
        if(samples<12 || samples>2048 || samples%2) throw std::runtime_error("Use 12-2048 even samples.");
        for(int i=2;i<argc;i++)bake(argv[i],samples);
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
