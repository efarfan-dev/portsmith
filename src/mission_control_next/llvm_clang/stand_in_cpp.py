"""One stand-in for the C++ standard library: declarations of the parts that are used most.

It is for reading, never for building: nothing here works, it only has the right names and types, so that
Clang understands the code that uses them. See stand_in_headers. A part that is not here leaves the
code that uses it unread, and the report says how many files were only read in part.
"""

TEXT = r"""#pragma once
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <cctype>
#include <clocale>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <cinttypes>
#include <cerrno>
#include <csignal>
void *operator new(size_t);
void *operator new[](size_t);
void operator delete(void *) noexcept;
void operator delete[](void *) noexcept;
inline void *operator new(size_t, void *place) noexcept { return place; }
inline void *operator new[](size_t, void *place) noexcept { return place; }
namespace std {
using ::ptrdiff_t;
using ::size_t;
typedef decltype(nullptr) nullptr_t;
enum class byte : unsigned char {};
typedef ptrdiff_t streamsize;
typedef long long streamoff;
typedef long long streampos;
struct nothrow_t {};
extern const nothrow_t nothrow;
enum class align_val_t : size_t {};
using ::abs;
inline double abs(double v) { return v; }
inline float abs(float v) { return v; }
inline long double abs(long double v) { return v; }
inline long abs(long v) { return v; }
inline long long abs(long long v) { return v; }

template <class T, T V> struct integral_constant {
  static constexpr T value = V;
  typedef T value_type;
  typedef integral_constant type;
  constexpr operator T() const noexcept { return V; }
  constexpr T operator()() const noexcept { return V; }
};
template <bool B> using bool_constant = integral_constant<bool, B>;
typedef bool_constant<true> true_type;
typedef bool_constant<false> false_type;
template <class...> using void_t = void;
template <bool B, class T = void> struct enable_if {};
template <class T> struct enable_if<true, T> { typedef T type; };
template <bool B, class T = void> using enable_if_t = typename enable_if<B, T>::type;
template <bool B, class T, class F> struct conditional { typedef T type; };
template <class T, class F> struct conditional<false, T, F> { typedef F type; };
template <bool B, class T, class F> using conditional_t = typename conditional<B, T, F>::type;
template <class T> struct type_identity { typedef T type; };
template <class T> struct remove_const { typedef T type; };
template <class T> struct remove_const<const T> { typedef T type; };
template <class T> struct remove_volatile { typedef T type; };
template <class T> struct remove_volatile<volatile T> { typedef T type; };
template <class T> struct remove_cv { typedef typename remove_volatile<typename remove_const<T>::type>::type type; };
template <class T> struct remove_reference { typedef T type; };
template <class T> struct remove_reference<T &> { typedef T type; };
template <class T> struct remove_reference<T &&> { typedef T type; };
template <class T> struct remove_pointer { typedef T type; };
template <class T> struct remove_pointer<T *> { typedef T type; };
template <class T> struct remove_pointer<T *const> { typedef T type; };
template <class T> struct remove_extent { typedef T type; };
template <class T> struct remove_extent<T[]> { typedef T type; };
template <class T, size_t N> struct remove_extent<T[N]> { typedef T type; };
template <class T> struct remove_cvref { typedef typename remove_cv<typename remove_reference<T>::type>::type type; };
template <class T> struct add_const { typedef const T type; };
template <class T> struct add_volatile { typedef volatile T type; };
template <class T> struct add_cv { typedef const volatile T type; };
template <class T> struct add_pointer { typedef typename remove_reference<T>::type *type; };
template <class T, class = void> struct add_lvalue_reference { typedef T type; };
template <class T> struct add_lvalue_reference<T, void_t<T &>> { typedef T &type; };
template <class T, class = void> struct add_rvalue_reference { typedef T type; };
template <class T> struct add_rvalue_reference<T, void_t<T &&>> { typedef T &&type; };
template <class T> struct decay {
 private:
  typedef typename remove_reference<T>::type U;
 public:
  typedef conditional_t<__is_array(U), typename remove_extent<U>::type *,
                        conditional_t<__is_function(U), typename add_pointer<U>::type, typename remove_cv<U>::type>> type;
};
template <class T> struct make_signed { typedef __make_signed(T) type; };
template <class T> struct make_unsigned { typedef __make_unsigned(T) type; };
template <class T, bool = __is_enum(T)> struct underlying_type {};
template <class T> struct underlying_type<T, true> { typedef __underlying_type(T) type; };
#define PORTSMITH_SHORT(name) template <class T> using name##_t = typename name<T>::type;
PORTSMITH_SHORT(remove_const) PORTSMITH_SHORT(remove_volatile) PORTSMITH_SHORT(remove_cv)
PORTSMITH_SHORT(remove_reference) PORTSMITH_SHORT(remove_pointer) PORTSMITH_SHORT(remove_extent)
PORTSMITH_SHORT(remove_cvref) PORTSMITH_SHORT(add_const) PORTSMITH_SHORT(add_pointer)
PORTSMITH_SHORT(add_lvalue_reference) PORTSMITH_SHORT(add_rvalue_reference) PORTSMITH_SHORT(decay)
PORTSMITH_SHORT(make_signed) PORTSMITH_SHORT(make_unsigned) PORTSMITH_SHORT(underlying_type)
template <class T> typename add_rvalue_reference<T>::type declval() noexcept;
#define PORTSMITH_ASKS(name, value_) \
  template <class T> struct name : bool_constant<(value_)> {}; \
  template <class T> inline constexpr bool name##_v = name<T>::value;
PORTSMITH_ASKS(is_integral, __is_integral(T)) PORTSMITH_ASKS(is_floating_point, __is_floating_point(T))
PORTSMITH_ASKS(is_arithmetic, __is_arithmetic(T)) PORTSMITH_ASKS(is_signed, __is_signed(T))
PORTSMITH_ASKS(is_unsigned, __is_unsigned(T)) PORTSMITH_ASKS(is_enum, __is_enum(T))
PORTSMITH_ASKS(is_class, __is_class(T)) PORTSMITH_ASKS(is_union, __is_union(T)) PORTSMITH_ASKS(is_array, __is_array(T))
PORTSMITH_ASKS(is_pointer, __is_pointer(T)) PORTSMITH_ASKS(is_function, __is_function(T))
PORTSMITH_ASKS(is_volatile, __is_volatile(T)) PORTSMITH_ASKS(is_void, __is_void(T)) PORTSMITH_ASKS(is_const, __is_const(T))
PORTSMITH_ASKS(is_reference, __is_reference(T)) PORTSMITH_ASKS(is_lvalue_reference, __is_lvalue_reference(T))
PORTSMITH_ASKS(is_rvalue_reference, __is_rvalue_reference(T)) PORTSMITH_ASKS(is_fundamental, __is_fundamental(T))
PORTSMITH_ASKS(is_scalar, __is_scalar(T)) PORTSMITH_ASKS(is_object, __is_object(T))
PORTSMITH_ASKS(is_member_pointer, __is_member_pointer(T)) PORTSMITH_ASKS(is_empty, __is_empty(T))
PORTSMITH_ASKS(is_pod, __is_pod(T)) PORTSMITH_ASKS(is_trivial, __is_trivial(T))
PORTSMITH_ASKS(is_trivially_copyable, __is_trivially_copyable(T)) PORTSMITH_ASKS(is_standard_layout, __is_standard_layout(T))
PORTSMITH_ASKS(is_final, __is_final(T)) PORTSMITH_ASKS(is_abstract, __is_abstract(T))
PORTSMITH_ASKS(is_polymorphic, __is_polymorphic(T))
PORTSMITH_ASKS(is_default_constructible, __is_constructible(T)) PORTSMITH_ASKS(is_copy_constructible, __is_constructible(T, const T &))
PORTSMITH_ASKS(is_move_constructible, __is_constructible(T, T &&)) PORTSMITH_ASKS(is_copy_assignable, __is_assignable(T &, const T &))
PORTSMITH_ASKS(is_move_assignable, __is_assignable(T &, T &&)) PORTSMITH_ASKS(is_destructible, true)
PORTSMITH_ASKS(is_nothrow_move_constructible, __is_nothrow_constructible(T, T &&))
PORTSMITH_ASKS(is_nothrow_move_assignable, __is_nothrow_assignable(T &, T &&))
PORTSMITH_ASKS(is_nothrow_default_constructible, __is_nothrow_constructible(T))
PORTSMITH_ASKS(is_nothrow_copy_constructible, __is_nothrow_constructible(T, const T &))
PORTSMITH_ASKS(is_trivially_destructible, __is_trivially_destructible(T)) PORTSMITH_ASKS(is_nothrow_destructible, true)
PORTSMITH_ASKS(alignment_of_portsmith, alignof(T))
#define PORTSMITH_ASKS2(name, value_) \
  template <class T, class U> struct name : bool_constant<(value_)> {}; \
  template <class T, class U> inline constexpr bool name##_v = name<T, U>::value;
PORTSMITH_ASKS2(is_same, __is_same(T, U)) PORTSMITH_ASKS2(is_base_of, __is_base_of(T, U))
PORTSMITH_ASKS2(is_convertible, __is_convertible(T, U)) PORTSMITH_ASKS2(is_assignable, __is_assignable(T, U))
PORTSMITH_ASKS2(is_nothrow_assignable, __is_nothrow_assignable(T, U))
template <class T, class... A> struct is_constructible : bool_constant<__is_constructible(T, A...)> {};
template <class T, class... A> inline constexpr bool is_constructible_v = __is_constructible(T, A...);
template <class T, class... A> struct is_nothrow_constructible : bool_constant<__is_nothrow_constructible(T, A...)> {};
template <class T, class... A> inline constexpr bool is_nothrow_constructible_v = __is_nothrow_constructible(T, A...);
template <class... B> struct conjunction : bool_constant<(B::value && ...)> {};
template <class... B> struct disjunction : bool_constant<(B::value || ...)> {};
template <class B> struct negation : bool_constant<!B::value> {};
template <class... B> inline constexpr bool conjunction_v = (B::value && ...);
template <class... B> inline constexpr bool disjunction_v = (B::value || ...);
template <class B> inline constexpr bool negation_v = !B::value;
template <class T> struct alignment_of : integral_constant<size_t, alignof(T)> {};
template <class T> struct extent : integral_constant<size_t, 0> {};
template <class T, size_t N> struct extent<T[N]> : integral_constant<size_t, N> {};
template <size_t S, size_t A = 8> struct aligned_storage { struct type { alignas(A) unsigned char data[S]; }; };
template <size_t S, size_t A = 8> using aligned_storage_t = typename aligned_storage<S, A>::type;
template <class... T> struct common_type;
template <class T> struct common_type<T> { typedef decay_t<T> type; };
template <class T, class U> struct common_type<T, U> { typedef decay_t<decltype(false ? declval<T>() : declval<U>())> type; };
template <class... T> using common_type_t = typename common_type<T...>::type;
template <class F, class... A> struct invoke_result { typedef decltype(declval<F>()(declval<A>()...)) type; };
template <class F, class... A> using invoke_result_t = typename invoke_result<F, A...>::type;
template <class F, class... A> struct is_invocable : true_type {};
template <class F, class... A> inline constexpr bool is_invocable_v = true;
template <class> struct result_of;
template <class F, class... A> struct result_of<F(A...)> : invoke_result<F, A...> {};

template <class T> constexpr remove_reference_t<T> &&move(T &&value) noexcept { return static_cast<remove_reference_t<T> &&>(value); }
template <class T> constexpr T &&forward(remove_reference_t<T> &value) noexcept { return static_cast<T &&>(value); }
template <class T> constexpr T &&forward(remove_reference_t<T> &&value) noexcept { return static_cast<T &&>(value); }
template <class T> constexpr const T &as_const(T &value) noexcept { return value; }
template <class T> constexpr T &&move_if_noexcept(T &value) noexcept { return static_cast<T &&>(value); }
template <class T> void swap(T &, T &) noexcept;
template <class T, class U = T> T exchange(T &, U &&);
template <class T> T *addressof(T &) noexcept;
template <class T> constexpr T *launder(T *p) noexcept { return p; }
struct in_place_t {};
inline constexpr in_place_t in_place{};
template <class T> struct in_place_type_t {};
template <class T> inline constexpr in_place_type_t<T> in_place_type{};
struct piecewise_construct_t {};
inline constexpr piecewise_construct_t piecewise_construct{};
template <size_t... N> struct index_sequence { static constexpr size_t size() { return sizeof...(N); } };
template <class T, T... N> struct integer_sequence {};
#if __has_builtin(__make_integer_seq)
template <class T, size_t... N> using portsmith_sequence = index_sequence<N...>;
template <size_t N> using make_index_sequence = __make_integer_seq<portsmith_sequence, size_t, N>;
template <class... T> using index_sequence_for = make_index_sequence<sizeof...(T)>;
#endif
template <class E> class initializer_list {
  const E *begin_;
  size_t size_;
 public:
  typedef E value_type;
  typedef const E &reference;
  typedef const E &const_reference;
  typedef size_t size_type;
  typedef const E *iterator;
  typedef const E *const_iterator;
  constexpr initializer_list() noexcept : begin_(nullptr), size_(0) {}
  constexpr size_t size() const noexcept { return size_; }
  constexpr const E *begin() const noexcept { return begin_; }
  constexpr const E *end() const noexcept { return begin_ + size_; }
};

struct input_iterator_tag {};
struct output_iterator_tag {};
struct forward_iterator_tag : input_iterator_tag {};
struct bidirectional_iterator_tag : forward_iterator_tag {};
struct random_access_iterator_tag : bidirectional_iterator_tag {};
template <class I, class = void> struct portsmith_traits {};
template <class I> struct portsmith_traits<I, void_t<typename I::iterator_category>> {
  typedef typename I::value_type value_type;
  typedef typename I::difference_type difference_type;
  typedef typename I::pointer pointer;
  typedef typename I::reference reference;
  typedef typename I::iterator_category iterator_category;
};
template <class I> struct iterator_traits : portsmith_traits<I> {};
template <class T> struct iterator_traits<T *> {
  typedef remove_cv_t<T> value_type;
  typedef ptrdiff_t difference_type;
  typedef T *pointer;
  typedef T &reference;
  typedef random_access_iterator_tag iterator_category;
};
template <class C, class T, class D = ptrdiff_t, class P = T *, class R = T &> struct iterator {
  typedef T value_type;
  typedef D difference_type;
  typedef P pointer;
  typedef R reference;
  typedef C iterator_category;
};
template <class T> struct portsmith_iterator {
  typedef remove_cv_t<T> value_type;
  typedef ptrdiff_t difference_type;
  typedef T *pointer;
  typedef T &reference;
  typedef random_access_iterator_tag iterator_category;
  portsmith_iterator();
  portsmith_iterator(const portsmith_iterator<remove_cv_t<T>> &);
  T &operator*() const;
  T *operator->() const;
  T &operator[](ptrdiff_t) const;
  portsmith_iterator &operator++();
  portsmith_iterator operator++(int);
  portsmith_iterator &operator--();
  portsmith_iterator operator--(int);
  portsmith_iterator operator+(ptrdiff_t) const;
  portsmith_iterator operator-(ptrdiff_t) const;
  portsmith_iterator &operator+=(ptrdiff_t);
  portsmith_iterator &operator-=(ptrdiff_t);
};
template <class T, class U> bool operator==(const portsmith_iterator<T> &, const portsmith_iterator<U> &);
template <class T, class U> bool operator!=(const portsmith_iterator<T> &, const portsmith_iterator<U> &);
template <class T, class U> bool operator<(const portsmith_iterator<T> &, const portsmith_iterator<U> &);
template <class T, class U> bool operator>(const portsmith_iterator<T> &, const portsmith_iterator<U> &);
template <class T, class U> bool operator<=(const portsmith_iterator<T> &, const portsmith_iterator<U> &);
template <class T, class U> bool operator>=(const portsmith_iterator<T> &, const portsmith_iterator<U> &);
template <class T, class U> ptrdiff_t operator-(const portsmith_iterator<T> &, const portsmith_iterator<U> &);
template <class I> struct reverse_iterator : I {
  reverse_iterator();
  explicit reverse_iterator(I);
  I base() const;
};
template <class C> struct back_insert_iterator {
  typedef output_iterator_tag iterator_category;
  typedef void value_type, difference_type, pointer, reference;
  template <class T> back_insert_iterator &operator=(T &&);
  back_insert_iterator &operator*();
  back_insert_iterator &operator++();
  back_insert_iterator operator++(int);
};
template <class C> back_insert_iterator<C> back_inserter(C &);
template <class C, class I> back_insert_iterator<C> inserter(C &, I);
template <class I> I make_move_iterator(I);
template <class I> typename iterator_traits<I>::difference_type distance(I, I);
template <class I, class N> void advance(I &, N);
template <class I> I next(I, ptrdiff_t = 1);
template <class I> I prev(I, ptrdiff_t = 1);
template <class C> auto begin(C &c) -> decltype(c.begin());
template <class C> auto end(C &c) -> decltype(c.end());
template <class T, size_t N> constexpr T *begin(T (&a)[N]) noexcept { return a; }
template <class T, size_t N> constexpr T *end(T (&a)[N]) noexcept { return a + N; }
template <class C> auto cbegin(const C &c) -> decltype(c.begin());
template <class C> auto cend(const C &c) -> decltype(c.end());
template <class C> auto size(const C &c) -> decltype(c.size());
template <class T, size_t N> constexpr size_t size(const T (&)[N]) noexcept { return N; }
template <class C> auto data(C &c) -> decltype(c.data());
template <class C> bool empty(const C &c);

template <class T> struct allocator {
  typedef T value_type;
  typedef T *pointer;
  typedef const T *const_pointer;
  typedef T &reference;
  typedef const T &const_reference;
  typedef size_t size_type;
  typedef ptrdiff_t difference_type;
  template <class U> struct rebind { typedef allocator<U> other; };
  allocator();
  template <class U> allocator(const allocator<U> &);
  T *allocate(size_t);
  void deallocate(T *, size_t);
};
template <class A> struct allocator_traits {
  typedef typename A::value_type value_type;
  typedef value_type *pointer;
  typedef const value_type *const_pointer;
  typedef size_t size_type;
  typedef ptrdiff_t difference_type;
  template <class U> using rebind_alloc = allocator<U>;
  static pointer allocate(A &, size_t);
  static void deallocate(A &, pointer, size_t);
};
template <class T> struct hash {
  size_t operator()(const T &) const;
};
template <class T = void> struct less { bool operator()(const T &, const T &) const; };
template <> struct less<void> { template <class T, class U> bool operator()(const T &, const U &) const; typedef void is_transparent; };
template <class T = void> struct greater { bool operator()(const T &, const T &) const; };
template <class T = void> struct equal_to { bool operator()(const T &, const T &) const; };
template <class T = void> struct plus { T operator()(const T &, const T &) const; };

template <class T, class U> struct pair {
  typedef T first_type;
  typedef U second_type;
  T first;
  U second;
  pair();
  pair(const T &, const U &);
  template <class V, class W> pair(V &&, W &&);
  template <class V, class W> pair(const pair<V, W> &);
  template <class... A, class... B> pair(piecewise_construct_t, A..., B...);
  void swap(pair &);
};
template <class T, class U> pair<decay_t<T>, decay_t<U>> make_pair(T &&, U &&);
#define PORTSMITH_ORDER(parameters, type) \
  template <parameters> bool operator==(const type &, const type &); \
  template <parameters> bool operator!=(const type &, const type &); \
  template <parameters> bool operator<(const type &, const type &); \
  template <parameters> bool operator>(const type &, const type &); \
  template <parameters> bool operator<=(const type &, const type &); \
  template <parameters> bool operator>=(const type &, const type &);
#define PORTSMITH_AND ,
PORTSMITH_ORDER(class T PORTSMITH_AND class U, pair<T PORTSMITH_AND U>)
template <class... T> struct tuple {
  constexpr tuple() {}
  template <class... U> constexpr tuple(U &&...) {}
};
template <> struct tuple<> {};
template <class... T> tuple(T...) -> tuple<T...>;
template <size_t N, class T> struct tuple_element;
template <class T, class... R> struct tuple_element<0, tuple<T, R...>> { typedef T type; };
template <size_t N, class T, class... R> struct tuple_element<N, tuple<T, R...>> : tuple_element<N - 1, tuple<R...>> {};
template <class T, class U> struct tuple_element<0, pair<T, U>> { typedef T type; };
template <class T, class U> struct tuple_element<1, pair<T, U>> { typedef U type; };
template <size_t N, class T> struct tuple_element<N, const T> { typedef const typename tuple_element<N, T>::type type; };
template <size_t N, class T> using tuple_element_t = typename tuple_element<N, T>::type;
template <class T> struct tuple_size;
template <class... T> struct tuple_size<tuple<T...>> : integral_constant<size_t, sizeof...(T)> {};
template <class T, class U> struct tuple_size<pair<T, U>> : integral_constant<size_t, 2> {};
template <class T> struct tuple_size<const T> : tuple_size<T> {};
template <class T> inline constexpr size_t tuple_size_v = tuple_size<T>::value;
template <size_t N, class... T> tuple_element_t<N, tuple<T...>> &get(tuple<T...> &);
template <size_t N, class... T> constexpr tuple_element_t<N, tuple<T...>> const &get(const tuple<T...> &);
template <size_t N, class... T> tuple_element_t<N, tuple<T...>> &&get(tuple<T...> &&);
template <size_t N, class T, class U> tuple_element_t<N, pair<T, U>> &get(pair<T, U> &);
template <size_t N, class T, class U> tuple_element_t<N, pair<T, U>> &&get(pair<T, U> &&);
template <size_t N, class T, class U> const tuple_element_t<N, pair<T, U>> &get(const pair<T, U> &);
template <class... T> tuple<decay_t<T>...> make_tuple(T &&...);
template <class... T> tuple<T &...> tie(T &...);
template <class... T> tuple<T &&...> forward_as_tuple(T &&...);

#define PORTSMITH_TYPES(T) \
  typedef T value_type; \
  typedef T &reference; \
  typedef const T &const_reference; \
  typedef T *pointer; \
  typedef const T *const_pointer; \
  typedef size_t size_type; \
  typedef ptrdiff_t difference_type;
#define PORTSMITH_RANGE(T) \
  typedef portsmith_iterator<T> iterator; \
  typedef portsmith_iterator<const T> const_iterator; \
  typedef std::reverse_iterator<iterator> reverse_iterator; \
  typedef std::reverse_iterator<const_iterator> const_reverse_iterator; \
  iterator begin(); \
  iterator end(); \
  const_iterator begin() const; \
  const_iterator end() const; \
  const_iterator cbegin() const; \
  const_iterator cend() const; \
  reverse_iterator rbegin(); \
  reverse_iterator rend(); \
  const_reverse_iterator rbegin() const; \
  const_reverse_iterator rend() const; \
  bool empty() const noexcept; \
  size_t size() const noexcept; \
  size_t max_size() const noexcept; \
  void clear() noexcept;
#define PORTSMITH_ENDS(T) \
  T &front(); \
  const T &front() const; \
  T &back(); \
  const T &back() const; \
  void push_back(const T &); \
  void push_back(T &&); \
  template <class... V> T &emplace_back(V &&...); \
  void pop_back();
#define PORTSMITH_LIST(name) \
  template <class T, class A = allocator<T>> struct name { \
    PORTSMITH_TYPES(T) \
    typedef A allocator_type; \
    PORTSMITH_RANGE(T) \
    PORTSMITH_ENDS(T) \
    name(); \
    explicit name(const A &); \
    explicit name(size_t); \
    name(size_t, const T &); \
    name(initializer_list<T>); \
    template <class I, class = typename iterator_traits<I>::iterator_category> name(I, I); \
    name &operator=(initializer_list<T>); \
    T &operator[](size_t); \
    const T &operator[](size_t) const; \
    T &at(size_t); \
    const T &at(size_t) const; \
    T *data() noexcept; \
    const T *data() const noexcept; \
    void resize(size_t); \
    void resize(size_t, const T &); \
    void reserve(size_t); \
    size_t capacity() const noexcept; \
    void shrink_to_fit(); \
    void assign(size_t, const T &); \
    template <class I, class = typename iterator_traits<I>::iterator_category> void assign(I, I); \
    void assign(initializer_list<T>); \
    iterator insert(const_iterator, const T &); \
    iterator insert(const_iterator, T &&); \
    iterator insert(const_iterator, size_t, const T &); \
    template <class I, class = typename iterator_traits<I>::iterator_category> iterator insert(const_iterator, I, I); \
    iterator insert(const_iterator, initializer_list<T>); \
    template <class... V> iterator emplace(const_iterator, V &&...); \
    iterator erase(const_iterator); \
    iterator erase(const_iterator, const_iterator); \
    void swap(name &); \
    void push_front(const T &); \
    template <class... V> T &emplace_front(V &&...); \
    void pop_front(); \
    void remove(const T &); \
    void sort(); \
    void reverse(); \
    template <class... V> void splice(const_iterator, V &&...); \
    A get_allocator() const; \
  }; \
  PORTSMITH_ORDER(class T PORTSMITH_AND class A, name<T PORTSMITH_AND A>)
PORTSMITH_LIST(vector) PORTSMITH_LIST(deque) PORTSMITH_LIST(list) PORTSMITH_LIST(forward_list)
template <class T, size_t N> struct array {
  PORTSMITH_TYPES(T)
  typedef T *iterator;
  typedef const T *const_iterator;
  T portsmith_items[N ? N : 1];
  constexpr T *begin() noexcept { return portsmith_items; }
  constexpr T *end() noexcept { return portsmith_items + N; }
  constexpr const T *begin() const noexcept { return portsmith_items; }
  constexpr const T *end() const noexcept { return portsmith_items + N; }
  constexpr const T *cbegin() const noexcept { return portsmith_items; }
  constexpr const T *cend() const noexcept { return portsmith_items + N; }
  constexpr size_t size() const noexcept { return N; }
  constexpr size_t max_size() const noexcept { return N; }
  constexpr bool empty() const noexcept { return N == 0; }
  constexpr T &operator[](size_t n) { return portsmith_items[n]; }
  constexpr const T &operator[](size_t n) const { return portsmith_items[n]; }
  T &at(size_t);
  const T &at(size_t) const;
  T &front();
  const T &front() const;
  T &back();
  const T &back() const;
  constexpr T *data() noexcept { return portsmith_items; }
  constexpr const T *data() const noexcept { return portsmith_items; }
  void fill(const T &);
};
template <class T, size_t N> struct tuple_size<array<T, N>> : integral_constant<size_t, N> {};
PORTSMITH_ORDER(class T PORTSMITH_AND size_t N, array<T PORTSMITH_AND N>)
#define PORTSMITH_LOOKUP(name, parameters, names, Key, Value, Added) \
  template <parameters> struct name { \
    typedef Value portsmith_value; \
    PORTSMITH_TYPES(portsmith_value) \
    typedef Key key_type; \
    PORTSMITH_RANGE(portsmith_value) \
    name(); \
    name(initializer_list<Value>); \
    template <class I> name(I, I); \
    name &operator=(initializer_list<Value>); \
    template <class W> iterator find(const W &); \
    template <class W> const_iterator find(const W &) const; \
    iterator find(const Key &); \
    const_iterator find(const Key &) const; \
    size_t count(const Key &) const; \
    bool contains(const Key &) const; \
    iterator lower_bound(const Key &); \
    iterator upper_bound(const Key &); \
    const_iterator lower_bound(const Key &) const; \
    const_iterator upper_bound(const Key &) const; \
    pair<iterator, iterator> equal_range(const Key &); \
    Added insert(const Value &); \
    Added insert(Value &&); \
    template <class V> Added insert(V &&); \
    template <class I> void insert(I, I); \
    void insert(initializer_list<Value>); \
    template <class... V> Added emplace(V &&...); \
    iterator erase(const_iterator); \
    iterator erase(iterator); \
    size_t erase(const Key &); \
    iterator erase(const_iterator, const_iterator); \
    void reserve(size_t); \
    size_t bucket_count() const; \
    void swap(name &);
#define PORTSMITH_BY_KEY(Key, T) \
  typedef T mapped_type; \
  T &operator[](const Key &); \
  T &operator[](Key &&); \
  T &at(const Key &); \
  const T &at(const Key &) const; \
  template <class... V> pair<iterator, bool> try_emplace(const Key &, V &&...); \
  template <class V> pair<iterator, bool> insert_or_assign(const Key &, V &&);
#define PORTSMITH_KT class K PORTSMITH_AND class T
PORTSMITH_LOOKUP(map, PORTSMITH_KT PORTSMITH_AND class C = less<K> PORTSMITH_AND class A = allocator<int>, , K, pair<const K PORTSMITH_AND T>, pair<iterator PORTSMITH_AND bool>)
PORTSMITH_BY_KEY(K, T) };
PORTSMITH_LOOKUP(unordered_map, PORTSMITH_KT PORTSMITH_AND class H = hash<K> PORTSMITH_AND class E = equal_to<K> PORTSMITH_AND class A = allocator<int>, , K, pair<const K PORTSMITH_AND T>, pair<iterator PORTSMITH_AND bool>)
PORTSMITH_BY_KEY(K, T) };
PORTSMITH_LOOKUP(multimap, PORTSMITH_KT PORTSMITH_AND class C = less<K> PORTSMITH_AND class A = allocator<int>, , K, pair<const K PORTSMITH_AND T>, iterator) };
PORTSMITH_LOOKUP(unordered_multimap, PORTSMITH_KT PORTSMITH_AND class H = hash<K> PORTSMITH_AND class E = equal_to<K> PORTSMITH_AND class A = allocator<int>, , K, pair<const K PORTSMITH_AND T>, iterator) };
PORTSMITH_LOOKUP(set, class K PORTSMITH_AND class C = less<K> PORTSMITH_AND class A = allocator<K>, , K, K, pair<iterator PORTSMITH_AND bool>) };
PORTSMITH_LOOKUP(multiset, class K PORTSMITH_AND class C = less<K> PORTSMITH_AND class A = allocator<K>, , K, K, iterator) };
PORTSMITH_LOOKUP(unordered_set, class K PORTSMITH_AND class H = hash<K> PORTSMITH_AND class E = equal_to<K> PORTSMITH_AND class A = allocator<K>, , K, K, pair<iterator PORTSMITH_AND bool>) };
template <class T, class C = deque<T>> struct queue {
  typedef T value_type;
  typedef size_t size_type;
  bool empty() const;
  size_t size() const;
  T &front();
  T &back();
  T &top();
  const T &top() const;
  void push(const T &);
  void push(T &&);
  template <class... V> void emplace(V &&...);
  void pop();
};
template <class T, class C = deque<T>> struct stack : queue<T, C> {};
template <class T, class C = vector<T>, class L = less<T>> struct priority_queue : queue<T, C> {};
template <size_t N> struct bitset {
  bitset();
  bitset(unsigned long long);
  bool operator[](size_t) const;
  bool test(size_t) const;
  bitset &set();
  bitset &set(size_t, bool = true);
  bitset &reset();
  bitset &reset(size_t);
  size_t count() const;
  size_t size() const;
  bool any() const;
  bool none() const;
  unsigned long to_ulong() const;
  unsigned long long to_ullong() const;
};

template <class C> struct char_traits {
  typedef C char_type;
  typedef int int_type;
  static size_t length(const C *);
  static int compare(const C *, const C *, size_t);
  static C *copy(C *, const C *, size_t);
  static constexpr int_type eof() { return -1; }
  static constexpr bool eq(C a, C b) { return a == b; }
};
template <class C, class X = char_traits<C>> struct basic_string_view {
  PORTSMITH_TYPES(C)
  typedef X traits_type;
  typedef const C *iterator;
  typedef const C *const_iterator;
  typedef std::reverse_iterator<portsmith_iterator<const C>> const_reverse_iterator;
  static constexpr size_t npos = size_t(-1);
  constexpr basic_string_view() noexcept {}
  constexpr basic_string_view(const C *) {}
  constexpr basic_string_view(const C *, size_t) {}
  constexpr const C *begin() const noexcept { return nullptr; }
  constexpr const C *end() const noexcept { return nullptr; }
  constexpr const C *cbegin() const noexcept { return nullptr; }
  constexpr const C *cend() const noexcept { return nullptr; }
  const_reverse_iterator rbegin() const;
  const_reverse_iterator rend() const;
  constexpr size_t size() const noexcept { return 0; }
  constexpr size_t length() const noexcept { return 0; }
  constexpr bool empty() const noexcept { return true; }
  constexpr const C *data() const noexcept { return nullptr; }
  const C &operator[](size_t) const;
  const C &at(size_t) const;
  const C &front() const;
  const C &back() const;
  void remove_prefix(size_t);
  void remove_suffix(size_t);
  basic_string_view substr(size_t = 0, size_t = npos) const;
  int compare(basic_string_view) const;
  int compare(size_t, size_t, basic_string_view) const;
  bool starts_with(basic_string_view) const;
  bool ends_with(basic_string_view) const;
  bool starts_with(C) const;
  bool ends_with(C) const;
#define PORTSMITH_FIND(name) \
  size_t name(basic_string_view<C, X>, size_t = 0) const; \
  size_t name(const C *, size_t = 0) const; \
  size_t name(C, size_t = 0) const;
  PORTSMITH_FIND(find) PORTSMITH_FIND(rfind) PORTSMITH_FIND(find_first_of) PORTSMITH_FIND(find_last_of)
  PORTSMITH_FIND(find_first_not_of) PORTSMITH_FIND(find_last_not_of)
};
template <class C, class X = char_traits<C>, class A = allocator<C>> struct basic_string {
  PORTSMITH_TYPES(C)
  typedef X traits_type;
  typedef A allocator_type;
  PORTSMITH_RANGE(C)
  static constexpr size_t npos = size_t(-1);
  basic_string();
  basic_string(const C *);
  basic_string(const C *, size_t);
  basic_string(size_t, C);
  basic_string(const basic_string &, size_t, size_t = npos);
  basic_string(initializer_list<C>);
  explicit basic_string(basic_string_view<C, X>);
  template <class I, class = typename iterator_traits<I>::iterator_category> basic_string(I, I);
  operator basic_string_view<C, X>() const noexcept;
  basic_string &operator=(const C *);
  basic_string &operator=(C);
  basic_string &operator+=(const basic_string &);
  basic_string &operator+=(const C *);
  basic_string &operator+=(C);
  basic_string &operator+=(basic_string_view<C, X>);
  C &operator[](size_t);
  const C &operator[](size_t) const;
  C &at(size_t);
  const C &at(size_t) const;
  C &front();
  const C &front() const;
  C &back();
  const C &back() const;
  size_t length() const noexcept;
  size_t capacity() const noexcept;
  void reserve(size_t = 0);
  void resize(size_t);
  void resize(size_t, C);
  void shrink_to_fit();
  void push_back(C);
  void pop_back();
  const C *c_str() const noexcept;
  C *data() noexcept;
  const C *data() const noexcept;
  basic_string substr(size_t = 0, size_t = npos) const;
  size_t copy(C *, size_t, size_t = 0) const;
  int compare(const basic_string &) const;
  int compare(const C *) const;
  int compare(size_t, size_t, const basic_string &) const;
  int compare(size_t, size_t, const C *) const;
  bool starts_with(basic_string_view<C, X>) const;
  bool ends_with(basic_string_view<C, X>) const;
#define PORTSMITH_ADD(name) \
  basic_string &name(const basic_string &); \
  basic_string &name(const basic_string &, size_t, size_t = npos); \
  basic_string &name(const C *); \
  basic_string &name(const C *, size_t); \
  basic_string &name(size_t, C); \
  template <class I, class = typename iterator_traits<I>::iterator_category> basic_string &name(I, I);
  PORTSMITH_ADD(append) PORTSMITH_ADD(assign)
  basic_string &insert(size_t, const basic_string &);
  basic_string &insert(size_t, const C *);
  basic_string &insert(size_t, size_t, C);
  iterator insert(const_iterator, C);
  template <class I> iterator insert(const_iterator, I, I);
  basic_string &erase(size_t = 0, size_t = npos);
  iterator erase(const_iterator);
  iterator erase(const_iterator, const_iterator);
  basic_string &replace(size_t, size_t, const basic_string &);
  basic_string &replace(size_t, size_t, const C *);
  basic_string &replace(size_t, size_t, size_t, C);
  void swap(basic_string &);
  size_t find(const basic_string &, size_t = 0) const noexcept;
  size_t rfind(const basic_string &, size_t = npos) const noexcept;
  PORTSMITH_FIND(find) PORTSMITH_FIND(rfind) PORTSMITH_FIND(find_first_of) PORTSMITH_FIND(find_last_of)
  PORTSMITH_FIND(find_first_not_of) PORTSMITH_FIND(find_last_not_of)
};
#define PORTSMITH_CXA class C PORTSMITH_AND class X PORTSMITH_AND class A
#define PORTSMITH_TEXT basic_string<C PORTSMITH_AND X PORTSMITH_AND A>
#define PORTSMITH_JOIN(one, other) template <class C, class X, class A> basic_string<C, X, A> operator+(one, other);
PORTSMITH_JOIN(const PORTSMITH_TEXT &, const PORTSMITH_TEXT &) PORTSMITH_JOIN(const PORTSMITH_TEXT &, const C *)
PORTSMITH_JOIN(const C *, const PORTSMITH_TEXT &) PORTSMITH_JOIN(const PORTSMITH_TEXT &, C) PORTSMITH_JOIN(C, const PORTSMITH_TEXT &)
#define PORTSMITH_COMPARE(op) \
  template <class C, class X, class A> bool operator op(const basic_string<C, X, A> &, const basic_string<C, X, A> &); \
  template <class C, class X, class A> bool operator op(const basic_string<C, X, A> &, const C *); \
  template <class C, class X, class A> bool operator op(const C *, const basic_string<C, X, A> &); \
  template <class C, class X> constexpr bool operator op(basic_string_view<C, X>, basic_string_view<C, X>) { return true; } \
  template <class C, class X> constexpr bool operator op(basic_string_view<C, X>, const C *) { return true; } \
  template <class C, class X> constexpr bool operator op(const C *, basic_string_view<C, X>) { return true; }
PORTSMITH_COMPARE(==) PORTSMITH_COMPARE(!=) PORTSMITH_COMPARE(<) PORTSMITH_COMPARE(>) PORTSMITH_COMPARE(<=) PORTSMITH_COMPARE(>=)
typedef basic_string<char> string;
typedef basic_string<wchar_t> wstring;
typedef basic_string<char16_t> u16string;
typedef basic_string<char32_t> u32string;
typedef basic_string_view<char> string_view;
typedef basic_string_view<wchar_t> wstring_view;
inline namespace literals { inline namespace string_literals {
string operator""s(const char *, size_t);
} inline namespace string_view_literals {
constexpr string_view operator""sv(const char *text, size_t size) noexcept { return string_view(text, size); }
} }
#define PORTSMITH_TO(type) string to_string(type); wstring to_wstring(type);
PORTSMITH_TO(int) PORTSMITH_TO(long) PORTSMITH_TO(long long) PORTSMITH_TO(unsigned) PORTSMITH_TO(unsigned long)
PORTSMITH_TO(unsigned long long) PORTSMITH_TO(float) PORTSMITH_TO(double) PORTSMITH_TO(long double)
int stoi(const string &, size_t * = nullptr, int = 10);
long stol(const string &, size_t * = nullptr, int = 10);
unsigned long stoul(const string &, size_t * = nullptr, int = 10);
long long stoll(const string &, size_t * = nullptr, int = 10);
unsigned long long stoull(const string &, size_t * = nullptr, int = 10);
float stof(const string &, size_t * = nullptr);
double stod(const string &, size_t * = nullptr);

struct exception {
  exception() noexcept;
  exception(const exception &) noexcept;
  virtual ~exception();
  virtual const char *what() const noexcept;
};
#define PORTSMITH_ERROR(name, base) \
  struct name : base { \
    explicit name(const string &); \
    explicit name(const char *); \
  };
PORTSMITH_ERROR(logic_error, exception) PORTSMITH_ERROR(runtime_error, exception)
PORTSMITH_ERROR(invalid_argument, logic_error) PORTSMITH_ERROR(out_of_range, logic_error)
PORTSMITH_ERROR(length_error, logic_error) PORTSMITH_ERROR(domain_error, logic_error)
PORTSMITH_ERROR(range_error, runtime_error) PORTSMITH_ERROR(overflow_error, runtime_error)
PORTSMITH_ERROR(underflow_error, runtime_error)
struct bad_alloc : exception {};
struct bad_cast : exception {};
struct error_category { const char *name() const; string message(int) const; };
const error_category &generic_category() noexcept;
const error_category &system_category() noexcept;
enum class errc { no_such_file_or_directory = 2, io_error = 5, bad_file_descriptor = 9, not_enough_memory = 12, permission_denied = 13, file_exists = 17, invalid_argument = 22, result_out_of_range = 34, not_supported = 95 };
struct error_condition { error_condition(); error_condition(int, const error_category &); };
struct error_code {
  error_code() noexcept;
  error_code(int, const error_category &) noexcept;
  int value() const noexcept;
  string message() const;
  const error_category &category() const noexcept;
  void clear() noexcept;
  void assign(int, const error_category &);
  explicit operator bool() const noexcept;
};
error_code make_error_code(errc) noexcept;
struct system_error : runtime_error { system_error(error_code, const char * = ""); system_error(error_code, const string &); system_error(int, const error_category &, const char * = ""); const error_code &code() const noexcept; };
typedef void *exception_ptr;
exception_ptr current_exception() noexcept;
[[noreturn]] void rethrow_exception(exception_ptr);
[[noreturn]] void terminate() noexcept;
int uncaught_exceptions() noexcept;
class type_info {
 public:
  virtual ~type_info();
  const char *name() const noexcept;
  size_t hash_code() const noexcept;
  bool operator==(const type_info &) const noexcept;
  bool operator!=(const type_info &) const noexcept;
};
struct type_index { type_index(const type_info &); size_t hash_code() const; const char *name() const; };

struct ios_base {
  typedef int fmtflags, iostate, openmode, seekdir;
  static constexpr openmode in = 1, out = 2, app = 4, ate = 8, trunc = 16, binary = 32;
  static constexpr seekdir beg = 0, cur = 1, end = 2;
  static constexpr iostate goodbit = 0, badbit = 1, failbit = 2, eofbit = 4;
  static constexpr fmtflags hex = 1, dec = 2, oct = 4, left = 8, right = 16, fixed = 32, basefield = 7, boolalpha = 64, skipws = 128, internal = 256, adjustfield = 304, showbase = 512, uppercase = 1024, scientific = 2048, floatfield = 2080, showpoint = 4096;
  streamsize width() const;
  streamsize width(streamsize);
  streamsize precision() const;
  streamsize precision(streamsize);
  fmtflags flags() const;
  fmtflags flags(fmtflags);
  fmtflags setf(fmtflags);
  fmtflags setf(fmtflags, fmtflags);
  void unsetf(fmtflags);
  static bool sync_with_stdio(bool = true);
  static int xalloc();
  long &iword(int);
};
template <class C, class X = char_traits<C>> struct basic_streambuf {};
template <class C, class X = char_traits<C>> struct basic_ios : ios_base {
  typedef C char_type;
  typedef typename X::int_type int_type;
  bool good() const;
  bool bad() const;
  bool fail() const;
  bool eof() const;
  bool operator!() const;
  explicit operator bool() const;
  iostate rdstate() const;
  void clear(iostate = 0);
  void setstate(iostate);
  void exceptions(iostate);
  C fill() const;
  C fill(C);
  basic_streambuf<C, X> *rdbuf() const;
  basic_streambuf<C, X> *rdbuf(basic_streambuf<C, X> *);
};
#define PORTSMITH_EACH(action) \
  action(bool) action(short) action(unsigned short) action(int) action(unsigned) action(long) action(unsigned long) \
  action(long long) action(unsigned long long) action(float) action(double) action(long double)
template <class C, class X = char_traits<C>> struct basic_ostream : virtual basic_ios<C, X> {
  explicit basic_ostream(basic_streambuf<C, X> *);
#define PORTSMITH_OUT(type) basic_ostream &operator<<(type);
  PORTSMITH_EACH(PORTSMITH_OUT)
  basic_ostream &operator<<(const void *);
  basic_ostream &operator<<(nullptr_t);
  basic_ostream &operator<<(basic_streambuf<C, X> *);
  basic_ostream &operator<<(basic_ostream &(*)(basic_ostream &));
  basic_ostream &operator<<(basic_ios<C, X> &(*)(basic_ios<C, X> &));
  basic_ostream &operator<<(ios_base &(*)(ios_base &));
  basic_ostream &put(C);
  basic_ostream &write(const C *, streamsize);
  basic_ostream &flush();
  streampos tellp();
  basic_ostream &seekp(streampos);
  basic_ostream &seekp(streamoff, int);
};
template <class X> basic_ostream<char, X> &operator<<(basic_ostream<char, X> &, char);
template <class X> basic_ostream<char, X> &operator<<(basic_ostream<char, X> &, signed char);
template <class X> basic_ostream<char, X> &operator<<(basic_ostream<char, X> &, unsigned char);
template <class X> basic_ostream<char, X> &operator<<(basic_ostream<char, X> &, const char *);
template <class X> basic_ostream<char, X> &operator<<(basic_ostream<char, X> &, const unsigned char *);
template <class C, class X> basic_ostream<C, X> &operator<<(basic_ostream<C, X> &, const C *);
template <class C, class X, class A> basic_ostream<C, X> &operator<<(basic_ostream<C, X> &, const basic_string<C, X, A> &);
template <class C, class X> basic_ostream<C, X> &operator<<(basic_ostream<C, X> &, basic_string_view<C, X>);
template <class C, class X> basic_ostream<C, X> &operator<<(basic_ostream<C, X> &, const error_code &);
template <class C, class X = char_traits<C>> struct basic_istream : virtual basic_ios<C, X> {
  explicit basic_istream(basic_streambuf<C, X> *);
#define PORTSMITH_IN(type) basic_istream &operator>>(type &);
  PORTSMITH_EACH(PORTSMITH_IN)
  basic_istream &operator>>(void *&);
  basic_istream &operator>>(basic_istream &(*)(basic_istream &));
  basic_istream &operator>>(ios_base &(*)(ios_base &));
  streamsize gcount() const;
  typename X::int_type get();
  basic_istream &get(C &);
  basic_istream &get(C *, streamsize);
  basic_istream &getline(C *, streamsize);
  basic_istream &getline(C *, streamsize, C);
  basic_istream &ignore(streamsize = 1, int = -1);
  typename X::int_type peek();
  basic_istream &read(C *, streamsize);
  streamsize readsome(C *, streamsize);
  basic_istream &putback(C);
  basic_istream &unget();
  streampos tellg();
  basic_istream &seekg(streampos);
  basic_istream &seekg(streamoff, int);
};
template <class X> basic_istream<char, X> &operator>>(basic_istream<char, X> &, char &);
template <class X> basic_istream<char, X> &operator>>(basic_istream<char, X> &, unsigned char &);
template <class X> basic_istream<char, X> &operator>>(basic_istream<char, X> &, char *);
template <class C, class X, class A> basic_istream<C, X> &operator>>(basic_istream<C, X> &, basic_string<C, X, A> &);
template <class C, class X, class A> basic_istream<C, X> &getline(basic_istream<C, X> &, basic_string<C, X, A> &);
template <class C, class X, class A> basic_istream<C, X> &getline(basic_istream<C, X> &, basic_string<C, X, A> &, C);
template <class C, class X = char_traits<C>> struct basic_iostream : basic_istream<C, X>, basic_ostream<C, X> {
  explicit basic_iostream(basic_streambuf<C, X> *);
};
#define PORTSMITH_FILE(name, base, mode_) \
  template <class C, class X = char_traits<C>> struct name : base<C, X> { \
    name(); \
    explicit name(const char *, int = mode_); \
    explicit name(const string &, int = mode_); \
    bool is_open() const; \
    void open(const char *, int = mode_); \
    void open(const string &, int = mode_); \
    void close(); \
  };
PORTSMITH_FILE(basic_ifstream, basic_istream, 1) PORTSMITH_FILE(basic_ofstream, basic_ostream, 2)
PORTSMITH_FILE(basic_fstream, basic_iostream, 3)
template <class C, class X = char_traits<C>> struct basic_stringbuf : basic_streambuf<C, X> { basic_string<C, X> str() const; };
#define PORTSMITH_TEXT_STREAM(name, base) \
  template <class C, class X = char_traits<C>> struct name : base<C, X> { \
    name(); \
    explicit name(int); \
    explicit name(const basic_string<C, X> &, int = 3); \
    basic_string<C, X> str() const; \
    void str(const basic_string<C, X> &); \
    basic_stringbuf<C, X> *rdbuf() const; \
  };
PORTSMITH_TEXT_STREAM(basic_istringstream, basic_istream) PORTSMITH_TEXT_STREAM(basic_ostringstream, basic_ostream)
PORTSMITH_TEXT_STREAM(basic_stringstream, basic_iostream)
typedef basic_ios<char> ios;
typedef basic_streambuf<char> streambuf;
typedef basic_stringbuf<char> stringbuf;
typedef basic_ostream<char> ostream;
typedef basic_istream<char> istream;
typedef basic_iostream<char> iostream;
typedef basic_ostream<wchar_t> wostream;
typedef basic_istream<wchar_t> wistream;
typedef basic_ifstream<char> ifstream;
typedef basic_ofstream<char> ofstream;
typedef basic_fstream<char> fstream;
typedef basic_istringstream<char> istringstream;
typedef basic_ostringstream<char> ostringstream;
typedef basic_stringstream<char> stringstream;
typedef basic_stringstream<wchar_t> wstringstream;
extern ostream cout, cerr, clog;
extern istream cin;
extern wostream wcout, wcerr, wclog;
extern wistream wcin;
template <class C, class X> basic_ostream<C, X> &endl(basic_ostream<C, X> &);
template <class C, class X> basic_ostream<C, X> &flush(basic_ostream<C, X> &);
template <class C, class X> basic_istream<C, X> &ws(basic_istream<C, X> &);
#define PORTSMITH_SWITCH(name) ios_base &name(ios_base &);
PORTSMITH_SWITCH(hex) PORTSMITH_SWITCH(dec) PORTSMITH_SWITCH(oct) PORTSMITH_SWITCH(fixed) PORTSMITH_SWITCH(scientific)
PORTSMITH_SWITCH(boolalpha) PORTSMITH_SWITCH(noboolalpha) PORTSMITH_SWITCH(left) PORTSMITH_SWITCH(right)
PORTSMITH_SWITCH(showbase) PORTSMITH_SWITCH(noshowbase) PORTSMITH_SWITCH(uppercase) PORTSMITH_SWITCH(skipws)
PORTSMITH_SWITCH(noskipws) PORTSMITH_SWITCH(showpos) PORTSMITH_SWITCH(defaultfloat) PORTSMITH_SWITCH(internal)
struct portsmith_setting {};
portsmith_setting setw(int);
portsmith_setting setprecision(int);
portsmith_setting setbase(int);
template <class C> portsmith_setting setfill(C);
template <class C, class X> basic_ostream<C, X> &operator<<(basic_ostream<C, X> &, portsmith_setting);
template <class C, class X> basic_istream<C, X> &operator>>(basic_istream<C, X> &, portsmith_setting);
template <class T, class C = char> struct istream_iterator : portsmith_iterator<T> { istream_iterator(); istream_iterator(basic_istream<C> &); };
template <class C, class X = char_traits<C>> struct istreambuf_iterator : portsmith_iterator<C> { istreambuf_iterator(); istreambuf_iterator(basic_istream<C, X> &); };
template <class T, class C = char> struct ostream_iterator : back_insert_iterator<int> { ostream_iterator(basic_ostream<C> &, const C * = nullptr); };
struct locale { locale(); explicit locale(const char *); static const locale &classic(); static locale global(const locale &); string name() const; };
template <class C> C toupper(C, const locale &);
template <class C> C tolower(C, const locale &);

template <class T> struct default_delete { void operator()(T *) const; };
template <class T, class D = default_delete<T>> struct unique_ptr {
  typedef remove_extent_t<T> element_type;
  typedef element_type *pointer;
  typedef D deleter_type;
  unique_ptr() noexcept;
  unique_ptr(nullptr_t) noexcept;
  explicit unique_ptr(pointer) noexcept;
  template <class E> unique_ptr(pointer, E &&) noexcept;
  unique_ptr(unique_ptr &&) noexcept;
  template <class U, class E> unique_ptr(unique_ptr<U, E> &&) noexcept;
  unique_ptr &operator=(unique_ptr &&) noexcept;
  unique_ptr &operator=(nullptr_t) noexcept;
  pointer get() const noexcept;
  pointer release() noexcept;
  void reset(pointer = nullptr) noexcept;
  void swap(unique_ptr &) noexcept;
  element_type &operator*() const;
  pointer operator->() const noexcept;
  element_type &operator[](size_t) const;
  explicit operator bool() const noexcept;
  D &get_deleter() noexcept;
};
template <class T> struct shared_ptr {
  typedef remove_extent_t<T> element_type;
  shared_ptr() noexcept;
  shared_ptr(nullptr_t) noexcept;
  template <class U> explicit shared_ptr(U *);
  template <class U, class D> shared_ptr(U *, D);
  shared_ptr(const shared_ptr &) noexcept;
  shared_ptr(shared_ptr &&) noexcept;
  template <class U> shared_ptr(const shared_ptr<U> &) noexcept;
  template <class U, class D> shared_ptr(unique_ptr<U, D> &&);
  shared_ptr &operator=(const shared_ptr &) noexcept;
  shared_ptr &operator=(shared_ptr &&) noexcept;
  element_type *get() const noexcept;
  element_type &operator*() const noexcept;
  element_type *operator->() const noexcept;
  explicit operator bool() const noexcept;
  void reset() noexcept;
  template <class U> void reset(U *);
  long use_count() const noexcept;
  bool unique() const noexcept;
  void swap(shared_ptr &) noexcept;
};
template <class T> struct weak_ptr {
  weak_ptr() noexcept;
  template <class U> weak_ptr(const shared_ptr<U> &) noexcept;
  shared_ptr<T> lock() const noexcept;
  bool expired() const noexcept;
  void reset() noexcept;
};
template <class T> struct enable_shared_from_this { shared_ptr<T> shared_from_this(); };
template <class T, class... A> enable_if_t<!is_array_v<T>, unique_ptr<T>> make_unique(A &&...);
template <class T> enable_if_t<is_array_v<T>, unique_ptr<T>> make_unique(size_t);
template <class T, class... A> shared_ptr<T> make_shared(A &&...);
template <class T, class U> shared_ptr<T> static_pointer_cast(const shared_ptr<U> &) noexcept;
template <class T, class U> shared_ptr<T> dynamic_pointer_cast(const shared_ptr<U> &) noexcept;
#define PORTSMITH_NULL(name, parameters, type) \
  template <parameters> bool operator==(const type &, nullptr_t) noexcept; \
  template <parameters> bool operator!=(const type &, nullptr_t) noexcept; \
  template <parameters> bool operator==(nullptr_t, const type &) noexcept; \
  template <parameters> bool operator!=(nullptr_t, const type &) noexcept;
PORTSMITH_NULL(, class T PORTSMITH_AND class D, unique_ptr<T PORTSMITH_AND D>)
PORTSMITH_NULL(, class T, shared_ptr<T>)
PORTSMITH_ORDER(class T, shared_ptr<T>)
PORTSMITH_ORDER(class T PORTSMITH_AND class D, unique_ptr<T PORTSMITH_AND D>)
template <class> struct function;
template <class R, class... A> struct function<R(A...)> {
  typedef R result_type;
  function() noexcept;
  function(nullptr_t) noexcept;
  function(const function &);
  template <class F, class = decltype(declval<F &>()(declval<A>()...))> function(F);
  function &operator=(const function &);
  R operator()(A...) const;
  explicit operator bool() const noexcept;
};
template <class R, class... A> bool operator==(const function<R(A...)> &, nullptr_t) noexcept;
template <class R, class... A> bool operator!=(const function<R(A...)> &, nullptr_t) noexcept;
template <class T> struct reference_wrapper { reference_wrapper(T &); operator T &() const; T &get() const; };
template <class T> reference_wrapper<T> ref(T &);
template <class T> reference_wrapper<const T> cref(const T &);
struct bad_function_call : exception {};
struct portsmith_bound { template <class... A> int operator()(A &&...) const; template <class R, class... A> operator function<R(A...)>() const; };
template <class F, class... A> portsmith_bound bind(F &&, A &&...);
template <class F> portsmith_bound mem_fn(F);
namespace placeholders { struct portsmith_place {}; extern portsmith_place _1, _2, _3, _4; }
struct nullopt_t { explicit constexpr nullopt_t(int) {} };
inline constexpr nullopt_t nullopt{0};
template <class T> struct optional {
  typedef T value_type;
  constexpr optional() noexcept;
  constexpr optional(nullopt_t) noexcept;
  template <class U = T, class = enable_if_t<__is_constructible(T, U &&)>> optional(U &&);
  template <class U = T> optional &operator=(U &&);
  optional &operator=(nullopt_t) noexcept;
  explicit operator bool() const noexcept;
  bool has_value() const noexcept;
  T &value();
  const T &value() const;
  template <class U> T value_or(U &&) const;
  T &operator*();
  const T &operator*() const;
  T *operator->();
  const T *operator->() const;
  void reset() noexcept;
  template <class... A> T &emplace(A &&...);
};
template <class T> optional<decay_t<T>> make_optional(T &&);
template <class T> bool operator==(const optional<T> &, nullopt_t);
template <class T> bool operator!=(const optional<T> &, nullopt_t);
struct any { any(); template <class T> any(T &&); bool has_value() const; const type_info &type() const; void reset(); };
template <class T> T any_cast(const any &);
struct monostate {};
template <class... T> struct variant {
  constexpr variant() {}
  template <class U> constexpr variant(U &&) {}
  template <class U, class... A> constexpr explicit variant(in_place_type_t<U>, A &&...) {}
  template <class U> variant &operator=(U &&);
  template <class U, class... A> U &emplace(A &&...);
  size_t index() const noexcept;
};
template <class U, class... T> bool holds_alternative(const variant<T...> &) noexcept;
template <class U, class... T> U &get(variant<T...> &);
template <class U, class... T> const U &get(const variant<T...> &);
template <class U, class... T> U *get_if(variant<T...> *) noexcept;
template <class U, class... T> const U *get_if(const variant<T...> *) noexcept;
template <class V, class... T> auto visit(V &&v, variant<T...> &) -> decltype(declval<V>()(declval<tuple_element_t<0, tuple<T...>> &>()));
template <class V, class... T> auto visit(V &&v, const variant<T...> &) -> decltype(declval<V>()(declval<const tuple_element_t<0, tuple<T...>> &>()));
struct bad_variant_access : exception {};
struct bad_optional_access : exception {};
template <class F, class... A> auto invoke(F &&f, A &&...a) -> decltype(declval<F>()(declval<A>()...));
template <class F, class T> auto apply(F &&, T &&) -> int;
template <class I> struct sub_match : pair<I, I> { bool matched; string str() const; ptrdiff_t length() const; operator string() const; };
template <class I> struct match_results {
  const sub_match<I> &operator[](size_t) const;
  size_t size() const;
  bool empty() const;
  string str(size_t = 0) const;
  ptrdiff_t length(size_t = 0) const;
  ptrdiff_t position(size_t = 0) const;
  sub_match<I> prefix() const;
  sub_match<I> suffix() const;
};
typedef match_results<portsmith_iterator<const char>> smatch;
typedef match_results<const char *> cmatch;
namespace regex_constants { enum syntax_option_type { ECMAScript = 1, icase = 2, extended = 4 }; }
template <class C, class X = char_traits<C>> struct basic_regex {
  static constexpr regex_constants::syntax_option_type ECMAScript = regex_constants::ECMAScript, icase = regex_constants::icase;
  basic_regex();
  explicit basic_regex(const C *, int = 1);
  explicit basic_regex(const basic_string<C> &, int = 1);
};
typedef basic_regex<char> regex;
typedef basic_regex<wchar_t> wregex;
struct sregex_token_iterator : portsmith_iterator<const sub_match<portsmith_iterator<const char>>> {
  sregex_token_iterator();
  template <class I, class C> sregex_token_iterator(I, I, const basic_regex<C> &, int = 0);
};
struct sregex_iterator : portsmith_iterator<const smatch> {
  sregex_iterator();
  template <class I, class C> sregex_iterator(I, I, const basic_regex<C> &);
};
struct regex_error : runtime_error { using runtime_error::runtime_error; };
template <class C, class X> bool regex_match(const basic_string<C> &, const basic_regex<C, X> &);
template <class C, class X, class M> bool regex_match(const basic_string<C> &, M &, const basic_regex<C, X> &);
template <class C, class X> bool regex_match(const C *, const basic_regex<C, X> &);
template <class C, class X, class M> bool regex_match(const C *, M &, const basic_regex<C, X> &);
template <class I, class C, class X, class = typename iterator_traits<I>::iterator_category> bool regex_match(I, I, const basic_regex<C, X> &);
template <class I, class M, class C, class X, class = typename iterator_traits<I>::iterator_category> bool regex_match(I, I, M &, const basic_regex<C, X> &);
template <class I, class M, class C, class X, class = typename iterator_traits<I>::iterator_category> bool regex_search(I, I, M &, const basic_regex<C, X> &);
template <class C, class X> bool regex_search(const basic_string<C> &, const basic_regex<C, X> &);
template <class C, class X, class M> bool regex_search(const basic_string<C> &, M &, const basic_regex<C, X> &);
template <class C, class X> basic_string<C> regex_replace(const basic_string<C> &, const basic_regex<C, X> &, const C *);

#define PORTSMITH_PLAIN_LIMITS(type, low, high, whole, signed_, bits) \
  template <> struct numeric_limits<type> { \
    static constexpr bool is_specialized = true, is_signed = signed_, is_integer = whole, is_exact = whole; \
    static constexpr bool has_infinity = !whole, has_quiet_NaN = !whole, is_iec559 = !whole, is_bounded = true, is_modulo = whole && !signed_; \
    static constexpr int digits = bits, digits10 = bits * 3 / 10, max_digits10 = whole ? 0 : 2 + bits * 3 / 10, radix = 2; \
    static constexpr type min() noexcept { return low; } \
    static constexpr type lowest() noexcept { return low; } \
    static constexpr type max() noexcept { return high; } \
    static constexpr type epsilon() noexcept { return static_cast<type>(0); } \
    static constexpr type infinity() noexcept { return static_cast<type>(0); } \
    static constexpr type quiet_NaN() noexcept { return static_cast<type>(0); } \
    static constexpr type denorm_min() noexcept { return static_cast<type>(0); } \
  };
template <class T> struct numeric_limits { static constexpr bool is_specialized = false; };
PORTSMITH_PLAIN_LIMITS(bool, false, true, true, false, 1)
PORTSMITH_PLAIN_LIMITS(char, char(char(-1) < char(0) ? -128 : 0), char(char(-1) < char(0) ? 127 : 255), true, (char(-1) < char(0)), 7)
PORTSMITH_PLAIN_LIMITS(signed char, -128, 127, true, true, 7)
PORTSMITH_PLAIN_LIMITS(unsigned char, 0, 255, true, false, 8)
PORTSMITH_PLAIN_LIMITS(short, -32768, 32767, true, true, 15)
PORTSMITH_PLAIN_LIMITS(unsigned short, 0, 65535, true, false, 16)
PORTSMITH_PLAIN_LIMITS(int, -__INT_MAX__ - 1, __INT_MAX__, true, true, 31)
PORTSMITH_PLAIN_LIMITS(unsigned, 0, __INT_MAX__ * 2U + 1U, true, false, 32)
PORTSMITH_PLAIN_LIMITS(long, -__LONG_MAX__ - 1L, __LONG_MAX__, true, true, (sizeof(long) * 8 - 1))
PORTSMITH_PLAIN_LIMITS(unsigned long, 0, __LONG_MAX__ * 2UL + 1UL, true, false, (sizeof(long) * 8))
PORTSMITH_PLAIN_LIMITS(long long, -__LONG_LONG_MAX__ - 1LL, __LONG_LONG_MAX__, true, true, 63)
PORTSMITH_PLAIN_LIMITS(unsigned long long, 0, __LONG_LONG_MAX__ * 2ULL + 1ULL, true, false, 64)
PORTSMITH_PLAIN_LIMITS(float, __FLT_MIN__, __FLT_MAX__, false, true, __FLT_MANT_DIG__)
PORTSMITH_PLAIN_LIMITS(double, __DBL_MIN__, __DBL_MAX__, false, true, __DBL_MANT_DIG__)
PORTSMITH_PLAIN_LIMITS(long double, __LDBL_MIN__, __LDBL_MAX__, false, true, __LDBL_MANT_DIG__)

template <class T> constexpr const T &min(const T &a, const T &b) { return b < a ? b : a; }
template <class T> constexpr const T &max(const T &a, const T &b) { return a < b ? b : a; }
template <class T, class F> constexpr const T &min(const T &a, const T &b, F f) { return f(b, a) ? b : a; }
template <class T, class F> constexpr const T &max(const T &a, const T &b, F f) { return f(a, b) ? b : a; }
template <class T> T min(initializer_list<T>);
template <class T> T max(initializer_list<T>);
template <class T> constexpr const T &clamp(const T &v, const T &, const T &) { return v; }
template <class I, class T> I find(I, I, const T &);
template <class I, class F> I find_if(I, I, F);
template <class I, class F> I find_if_not(I, I, F);
template <class I, class F> F for_each(I, I, F);
template <class I, class T> typename iterator_traits<I>::difference_type count(I, I, const T &);
template <class I, class F> typename iterator_traits<I>::difference_type count_if(I, I, F);
template <class I, class F> bool all_of(I, I, F);
template <class I, class F> bool any_of(I, I, F);
template <class I, class F> bool none_of(I, I, F);
template <class I, class O> O copy(I, I, O);
template <class I, class N, class O> O copy_n(I, N, O);
template <class I, class O, class F> O copy_if(I, I, O, F);
template <class I, class O> O copy_backward(I, I, O);
template <class I, class O> O move(I, I, O);
template <class I, class O, class F> O transform(I, I, O, F);
template <class I, class J, class O, class F> O transform(I, I, J, O, F);
template <class I, class T> void fill(I, I, const T &);
template <class I, class N, class T> I fill_n(I, N, const T &);
template <class I, class F> void generate(I, I, F);
template <class I> void sort(I, I);
template <class I, class F> void sort(I, I, F);
template <class I> void stable_sort(I, I);
template <class I, class F> void stable_sort(I, I, F);
template <class I> bool is_sorted(I, I);
template <class I> void reverse(I, I);
template <class I> I unique(I, I);
template <class I, class T> I remove(I, I, const T &);
template <class I, class F> I remove_if(I, I, F);
template <class I, class F> I partition(I, I, F);
template <class I, class F> I stable_partition(I, I, F);
template <class I> void nth_element(I, I, I);
template <class I> void partial_sort(I, I, I);
template <class I, class J, class T> T inner_product(I, I, J, T);
template <class I, class O> O partial_sum(I, I, O);
template <class I, class T> void replace(I, I, const T &, const T &);
template <class I, class J> bool equal(I, I, J);
template <class I, class J> bool equal(I, I, J, J);
template <class I, class J, class F> bool equal(I, I, J, F);
template <class I, class J> pair<I, J> mismatch(I, I, J);
template <class I, class J> bool lexicographical_compare(I, I, J, J);
template <class I, class T> I lower_bound(I, I, const T &);
template <class I, class T, class F> I lower_bound(I, I, const T &, F);
template <class I, class T> I upper_bound(I, I, const T &);
template <class I, class T> bool binary_search(I, I, const T &);
template <class I, class J> I search(I, I, J, J);
template <class I> I max_element(I, I);
template <class I> I min_element(I, I);
template <class I, class F> I max_element(I, I, F);
template <class I, class F> I min_element(I, I, F);
template <class I, class T> T accumulate(I, I, T);
template <class I, class T, class F> T accumulate(I, I, T, F);
template <class I, class T> void iota(I, I, T);
template <class I, class J> void iter_swap(I, J);
template <class I, class G> void shuffle(I, I, G &&);
template <class I> I rotate(I, I, I);
struct to_chars_result { char *ptr; errc ec; };
struct from_chars_result { const char *ptr; errc ec; };
template <class T> to_chars_result to_chars(char *, char *, T, int = 10);
template <class T> from_chars_result from_chars(const char *, const char *, T &, int = 10);

struct mt19937 { typedef unsigned result_type; mt19937(); explicit mt19937(unsigned); unsigned operator()(); static constexpr unsigned min() { return 0; } static constexpr unsigned max() { return 4294967295u; } void seed(unsigned); };
struct mt19937_64 { typedef unsigned long long result_type; mt19937_64(); explicit mt19937_64(unsigned long long); unsigned long long operator()(); };
typedef mt19937 default_random_engine;
struct random_device { unsigned operator()(); };
template <class T = int> struct uniform_int_distribution { uniform_int_distribution(); uniform_int_distribution(T, T); template <class G> T operator()(G &); };
template <class T = double> struct uniform_real_distribution { uniform_real_distribution(); uniform_real_distribution(T, T); template <class G> T operator()(G &); };

template <intmax_t N, intmax_t D = 1> struct ratio { static constexpr intmax_t num = N, den = D; };
typedef ratio<1, 1000000000> nano;
typedef ratio<1, 1000000> micro;
typedef ratio<1, 1000> milli;
namespace chrono {
template <class R, class P = ratio<1>> struct duration {
  typedef R rep;
  typedef P period;
  constexpr duration() = default;
  template <class S> constexpr explicit duration(const S &) {}
  template <class S, class Q> constexpr duration(const duration<S, Q> &) {}
  constexpr R count() const { return R(); }
  duration &operator+=(const duration &);
  static constexpr duration zero() { return duration(); }
};
typedef duration<long long, nano> nanoseconds;
typedef duration<long long, micro> microseconds;
typedef duration<long long, milli> milliseconds;
typedef duration<long long> seconds;
typedef duration<int, ratio<60>> minutes;
typedef duration<int, ratio<3600>> hours;
template <class T, class R, class P> constexpr T duration_cast(const duration<R, P> &) { return T(); }
template <class K, class D = nanoseconds> struct time_point {
  typedef D duration;
  D time_since_epoch() const;
  time_point &operator+=(const D &);
};
#define PORTSMITH_CLOCK(name) \
  struct name { \
    typedef nanoseconds duration; \
    typedef long long rep; \
    typedef std::chrono::time_point<name> time_point; \
    static time_point now() noexcept; \
    static time_t to_time_t(const time_point &) noexcept; \
    static time_point from_time_t(time_t) noexcept; \
  };
PORTSMITH_CLOCK(system_clock) PORTSMITH_CLOCK(steady_clock)
typedef steady_clock high_resolution_clock;
template <class K, class D> nanoseconds operator-(const time_point<K, D> &, const time_point<K, D> &);
template <class K, class D, class R, class P> time_point<K, D> operator+(const time_point<K, D> &, const duration<R, P> &);
template <class K, class D> bool operator<(const time_point<K, D> &, const time_point<K, D> &);
template <class K, class D> bool operator>(const time_point<K, D> &, const time_point<K, D> &);
template <class R, class P, class S, class Q> constexpr bool operator<(const duration<R, P> &, const duration<S, Q> &) { return true; }
template <class R, class P, class S, class Q> constexpr bool operator>(const duration<R, P> &, const duration<S, Q> &) { return true; }
}  // namespace chrono

enum memory_order { memory_order_relaxed, memory_order_consume, memory_order_acquire, memory_order_release, memory_order_acq_rel, memory_order_seq_cst };
template <class T> struct atomic {
  constexpr atomic() noexcept {}
  constexpr atomic(T) noexcept {}
  T load(memory_order = memory_order_seq_cst) const noexcept;
  void store(T, memory_order = memory_order_seq_cst) noexcept;
  T exchange(T, memory_order = memory_order_seq_cst) noexcept;
  bool compare_exchange_weak(T &, T, memory_order = memory_order_seq_cst, memory_order = memory_order_seq_cst) noexcept;
  bool compare_exchange_strong(T &, T, memory_order = memory_order_seq_cst, memory_order = memory_order_seq_cst) noexcept;
  T fetch_add(conditional_t<is_pointer_v<T>, ptrdiff_t, T>, memory_order = memory_order_seq_cst) noexcept;
  T fetch_sub(conditional_t<is_pointer_v<T>, ptrdiff_t, T>, memory_order = memory_order_seq_cst) noexcept;
  bool is_lock_free() const noexcept;
  static constexpr bool is_always_lock_free = true;
  operator T() const noexcept;
  T operator=(T) noexcept;
  T operator++() noexcept;
  T operator++(int) noexcept;
  T operator--() noexcept;
  T operator--(int) noexcept;
  T operator+=(T) noexcept;
  void wait(T, memory_order = memory_order_seq_cst) const noexcept;
  void notify_one() noexcept;
  void notify_all() noexcept;
};
typedef atomic<bool> atomic_bool;
typedef atomic<int> atomic_int;
typedef atomic<size_t> atomic_size_t;
struct atomic_flag { bool test_and_set(memory_order = memory_order_seq_cst) noexcept; void clear(memory_order = memory_order_seq_cst) noexcept; };
void atomic_thread_fence(memory_order) noexcept;
inline constexpr size_t hardware_destructive_interference_size = 64;
struct mutex { constexpr mutex() noexcept {} void lock(); void unlock(); bool try_lock(); };
struct recursive_mutex : mutex {};
struct shared_mutex : mutex { void lock_shared(); void unlock_shared(); };
struct adopt_lock_t {};
struct defer_lock_t {};
template <class M = mutex> struct lock_guard { explicit lock_guard(M &); lock_guard(M &, adopt_lock_t); };
template <class... M> struct scoped_lock { explicit scoped_lock(M &...); };
template <class M = mutex> struct unique_lock { unique_lock(); explicit unique_lock(M &); unique_lock(M &, defer_lock_t); void lock(); void unlock(); bool owns_lock() const; };
template <class M = mutex> struct shared_lock : unique_lock<M> { explicit shared_lock(M &); };
struct condition_variable {
  void notify_one() noexcept;
  void notify_all() noexcept;
  void wait(unique_lock<mutex> &);
  template <class F> void wait(unique_lock<mutex> &, F);
  template <class D, class F> bool wait_for(unique_lock<mutex> &, const D &, F);
};
struct once_flag {};
template <class F, class... A> void call_once(once_flag &, F &&, A &&...);
struct thread {
  struct id {};
  thread() noexcept;
  template <class F, class... A> explicit thread(F &&, A &&...);
  thread(thread &&) noexcept;
  thread &operator=(thread &&) noexcept;
  void join();
  void detach();
  bool joinable() const noexcept;
  id get_id() const noexcept;
  void *native_handle();
  static unsigned hardware_concurrency() noexcept;
};
struct jthread : thread { using thread::thread; };
namespace this_thread {
thread::id get_id() noexcept;
void yield() noexcept;
template <class D> void sleep_for(const D &);
template <class T> void sleep_until(const T &);
}  // namespace this_thread
template <class T> struct future { T get(); bool valid() const; void wait() const; };
template <class T> struct promise { future<T> get_future(); template <class U> void set_value(U &&); };
enum class launch { async = 1, deferred = 2 };
template <class F, class... A> future<invoke_result_t<F, A...>> async(F &&, A &&...);

namespace filesystem {
struct path {
  path();
  template <class S> path(const S &);
  path(const char *);
  path(const path &);
  path &operator=(const path &);
  path &operator/=(const path &);
  std::string string() const;
  std::string generic_string() const;
  const char *c_str() const;
  path filename() const;
  path extension() const;
  path stem() const;
  path parent_path() const;
  bool empty() const;
  bool is_absolute() const;
};
path operator/(const path &, const path &);
bool exists(const path &);
bool remove(const path &);
bool create_directory(const path &);
bool create_directories(const path &);
uintmax_t file_size(const path &);
path temp_directory_path();
path current_path();
bool is_directory(const path &);
}  // namespace filesystem
}  // namespace std
#undef PORTSMITH_AND
"""
